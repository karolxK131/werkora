"""Strażnik kopii i kopia plików ofert (etap 6a, E6-03a/E6-04a) – usługa „ops” w compose produkcyjnym.

    python -m app.ops check   # jednorazowo: archiwizacja WAL, świeżość kopii pełnej; kod 1 = problem
    python -m app.ops loop    # co OPS_INTERVAL s sprawdzenie, co MIRROR_INTERVAL s kopia plików ofert

Sprawdza (rolą właściciela schematu, MIGRATION_DATABASE_URL – widok pg_stat_archiver i pozycja WAL):

* archiwizacja WAL nie zgłasza błędów i nie zalega więcej niż jeden segment dłużej niż ``WAL_MAX_LAG_MIN``
  (domyślnie 5 min – próg alarmu z BACKUP_AND_RECOVERY §3.1; RPO z D-08 to 15 min),
* ostatnia kopia pełna (plik ``/ops/last-base-backup`` zapisywany przez wyceny-backup.sh) nie jest starsza niż
  ``BASE_BACKUP_MAX_AGE_H`` (domyślnie 26 h),
* kopia plików ofert do magazynu innego dostawcy (``MIRROR_S3_*``) przechodzi bez błędów.

Gdy wszystko w porządku – wywołuje ``OPS_HEARTBEAT_URL`` (np. monitor typu cron w Sentry albo monitor
„push” usługi dostępności): brak sygnału = alert u dostawcy monitoringu, także gdy padnie cały serwer.
Problemy trafiają do logów (ERROR) i do Sentry (bez danych klientów).
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger("wyceny.ops")
SEGS_PER_LOG = 0x100  # segmenty 16 MB


def _seg(walfile: str | None) -> tuple[int, int] | None:
    """Nazwa pliku WAL → (oś czasu, numer segmentu)."""
    if not walfile or len(walfile) < 24:
        return None
    try:
        return int(walfile[:8], 16), int(walfile[8:16], 16) * SEGS_PER_LOG + int(walfile[16:24], 16)
    except ValueError:
        return None


def archive_status(conn) -> dict:
    row = conn.exec_driver_sql(
        "SELECT a.last_archived_wal, a.last_archived_time, a.last_failed_wal, a.last_failed_time, "
        "pg_walfile_name(pg_current_wal_lsn()), current_setting('archive_mode') FROM pg_stat_archiver a").one()
    return {"last_archived_wal": row[0], "last_archived_time": row[1], "last_failed_wal": row[2],
            "last_failed_time": row[3], "current_wal": row[4], "archive_mode": row[5]}


def evaluate(st: dict, last_backup: datetime | None, now: datetime, *, wal_max_lag_min: int = 15,
             backup_max_age_h: int = 26, pending_since: datetime | None = None) -> list[str]:
    """Lista problemów (pusta = OK). Funkcja czysta – testowana bez bazy."""
    problems = []
    if st.get("archive_mode") != "on":
        problems.append("archiwizacja WAL wyłączona (archive_mode != on)")
    failed, archived = st.get("last_failed_time"), st.get("last_archived_time")
    if failed and (not archived or failed > archived):
        problems.append(f"ostatnia próba archiwizacji WAL nieudana ({failed.isoformat()})")
    cur, last = _seg(st.get("current_wal")), _seg(st.get("last_archived_wal"))
    behind = cur is not None and (last is None or (cur[0] == last[0] and cur[1] - last[1] > 1))
    if behind and pending_since and now - pending_since > timedelta(minutes=wal_max_lag_min):
        problems.append(f"WAL czeka na archiwizację dłużej niż {wal_max_lag_min} min")
    if last_backup is None:
        problems.append("brak informacji o kopii pełnej")
    elif now - last_backup > timedelta(hours=backup_max_age_h):
        problems.append(f"ostatnia kopia pełna starsza niż {backup_max_age_h} h ({last_backup.isoformat()})")
    return problems


def wal_behind(st: dict) -> bool:
    cur, last = _seg(st.get("current_wal")), _seg(st.get("last_archived_wal"))
    return cur is not None and (last is None or (cur[0] == last[0] and cur[1] - last[1] > 1))


def last_base_backup(path: Path) -> datetime | None:
    try:
        return datetime.fromisoformat(path.read_text().strip().replace("Z", "+00:00"))
    except (OSError, ValueError):
        return None


def heartbeat(url: str) -> None:
    if url:
        try:
            urllib.request.urlopen(url, timeout=10).read()
        except Exception as e:  # noqa: BLE001 – brak sygnału i tak wywoła alert u dostawcy monitoringu
            log.warning("Nie udało się wysłać sygnału do monitoringu: %s", type(e).__name__)


def _report(problems: list[str]) -> None:
    from .observability import _sentry_on

    for p in problems:
        log.error("Kopie zapasowe: %s", p)
    if problems and _sentry_on:
        import sentry_sdk

        sentry_sdk.capture_message("Kopie zapasowe: " + "; ".join(problems), level="error")


class Watch:
    def __init__(self):
        from sqlalchemy import create_engine

        from .config import settings

        self.engine = create_engine(settings.migration_database_url, pool_pre_ping=True)
        self.pending_since: datetime | None = None
        self.backup_file = Path(os.environ.get("OPS_BACKUP_FILE", "/ops/last-base-backup"))
        self.wal_lag = int(os.environ.get("WAL_MAX_LAG_MIN", "5"))
        self.backup_age = int(os.environ.get("BASE_BACKUP_MAX_AGE_H", "26"))

    def check(self) -> list[str]:
        now = datetime.now(timezone.utc)
        try:
            with self.engine.connect() as conn:
                st = archive_status(conn)
        except Exception as e:  # noqa: BLE001
            return [f"brak połączenia z bazą ({type(e).__name__})"]
        if wal_behind(st):
            self.pending_since = self.pending_since or now
        else:
            self.pending_since = None
        return evaluate(st, last_base_backup(self.backup_file), now, wal_max_lag_min=self.wal_lag,
                        backup_max_age_h=self.backup_age, pending_since=self.pending_since)


def run_mirror() -> list[str]:
    from .documents import mirror, mirror_target
    from .storage import get_storage

    if not os.environ.get("MIRROR_S3_BUCKET"):
        return []
    try:
        r = mirror(get_storage(), mirror_target())
    except Exception as e:  # noqa: BLE001
        return [f"kopia plików ofert nie powiodła się ({type(e).__name__})"]
    log.info("Kopia plików ofert: w magazynie %s, skopiowano %s", r["source"], r["copied"])
    return [f"kopia pliku: {e.split(':', 1)[0]}" for e in r["errors"]]


def run_retention() -> list[str]:
    """Codzienne usuwanie danych po okresie przechowywania (E7-04e, app/retention.py)."""
    from .retention import run

    try:
        run()
    except Exception as e:  # noqa: BLE001
        return [f"retencja danych nie powiodła się ({type(e).__name__})"]
    return []


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.ops", description="Strażnik kopii i kopia plików ofert")
    ap.add_argument("cmd", choices=["check", "loop"])
    a = ap.parse_args(argv)
    from . import main as _app  # noqa: F401 – logi JSON i Sentry jak w aplikacji

    w = Watch()
    if a.cmd == "check":
        problems = w.check() + run_mirror()
        _report(problems)
        print("OK" if not problems else "PROBLEMY:\n  - " + "\n  - ".join(problems))
        return 0 if not problems else 1
    interval = int(os.environ.get("OPS_INTERVAL", "300"))
    mirror_every = int(os.environ.get("MIRROR_INTERVAL", "3600"))
    url = os.environ.get("OPS_HEARTBEAT_URL", "")
    retention_every = int(os.environ.get("RETENTION_INTERVAL", "86400"))
    last_mirror, mirror_problems = 0.0, []
    last_retention, retention_problems = 0.0, []
    while True:
        if time.monotonic() - last_mirror >= mirror_every:
            mirror_problems, last_mirror = run_mirror(), time.monotonic()
        if retention_every > 0 and time.monotonic() - last_retention >= retention_every:
            retention_problems, last_retention = run_retention(), time.monotonic()
        problems = w.check() + mirror_problems + retention_problems
        _report(problems)
        if not problems:
            heartbeat(url)
        time.sleep(interval)


if __name__ == "__main__":
    sys.exit(main())
