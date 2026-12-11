"""Migracje schematu jako osobny krok wdrożenia (przegląd etapu 1, pkt 1).

Aplikacja (uvicorn) NIGDY nie zmienia schematu przy starcie. Schemat zmienia wyłącznie to
polecenie, uruchamiane jako osobne zadanie wdrożeniowe (produkcja) albo przez start.bat
(instalacja lokalna, jeden użytkownik):

    python -m app.migrate              # kopia (SQLite) + blokada + alembic upgrade head
    python -m app.migrate --status     # bieżąca i docelowa wersja schematu
    python -m app.migrate --check      # kod wyjścia 0 = aktualny, 3 = są migracje do wykonania

Zabezpieczenia:
- kolejność: dokładnie jedna gałąź migracji (jedna „głowa”); baza w wersji nieznanej kodowi
  (np. po cofnięciu kodu) zatrzymuje migrację z komunikatem zamiast zgadywać;
- równoczesne uruchomienie: PostgreSQL – blokada doradcza (pg_advisory_xact_lock w env.py,
  działa też dla „gołego” alembic), SQLite – plik blokady obok bazy;
- SQLite: przed migracją kopia z weryfikacją (app.backup); błąd kopii = brak migracji.
  PostgreSQL: kopia/PITR jest obowiązkiem procedury wdrożenia (DEPLOYMENT_GUIDE), nie tego polecenia.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine

from .config import BACKEND_DIR, settings

STALE_LOCK_SECONDS = 3600


class MigrationError(RuntimeError):
    pass


class NewerSchemaError(MigrationError):
    """Baza ma wersję schematu nieznaną temu kodowi (np. wycofanie do poprzedniej wersji po migracji)."""


def alembic_config(url: str | None = None) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    if url:
        cfg.attributes["database_url"] = url
    return cfg


def heads(cfg: Config | None = None) -> tuple[str, ...]:
    return tuple(ScriptDirectory.from_config(cfg or alembic_config()).get_heads())


def current_revision(url: str | None = None) -> str | None:
    eng = create_engine(url or settings.database_url)
    try:
        with eng.connect() as conn:
            return MigrationContext.configure(conn).get_current_revision()
    finally:
        eng.dispose()


def status(url: str | None = None) -> dict:
    cfg = alembic_config(url)
    script = ScriptDirectory.from_config(cfg)
    hs = tuple(script.get_heads())
    if len(hs) != 1:
        raise MigrationError(f"Migracje mają {len(hs)} gałęzie ({', '.join(hs)}). Połącz je (alembic merge) "
                             "przed wdrożeniem – kolejność musi być jednoznaczna.")
    cur = current_revision(url)
    if cur is not None:
        try:
            script.get_revision(cur)
        except Exception:  # noqa: BLE001 – alembic zgłasza różne typy dla nieznanej rewizji
            raise NewerSchemaError(f"Baza jest w wersji schematu {cur}, której ten kod nie zna (nowsza baza "
                                 "niż kod?). Wdróż właściwą wersję kodu albo odtwórz kopię bazy.") from None
    pending = [] if cur == hs[0] else [r.revision for r in script.iterate_revisions(hs[0], cur or "base")][::-1]
    return {"current": cur, "head": hs[0], "pending": pending}


@contextmanager
def sqlite_lock(db_file: Path):
    lock = db_file.with_name(db_file.name + ".migrate.lock")
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        age = time.time() - lock.stat().st_mtime
        hint = (" Blokada jest starsza niż godzina – jeśli żadna migracja nie trwa, usuń plik ręcznie."
                if age > STALE_LOCK_SECONDS else "")
        raise MigrationError(f"Inna migracja jest w toku (plik {lock.name}).{hint}") from None
    try:
        os.write(fd, f"pid={os.getpid()} time={time.time():.0f}\n".encode())
        os.close(fd)
        yield
    finally:
        lock.unlink(missing_ok=True)


def upgrade(url: str | None = None, backup: bool = True) -> dict:
    url = url or settings.migration_database_url  # rola właściciela schematu (etap 3b)
    st = status(url)
    if not st["pending"]:
        return {**st, "backup": None, "applied": []}
    cfg = alembic_config(url)
    if url.startswith("sqlite"):
        from . import backup as B

        db_file = B.db_path(url)
        with sqlite_lock(db_file):
            kopia = None
            if backup and db_file.is_file() and st["current"] is not None:
                kopia = B.create("przed-migracja", source=db_file)
            command.upgrade(cfg, "head")
    else:
        kopia = None
        command.upgrade(cfg, "head")  # blokada doradcza w migrations/env.py
    after = status(url)
    if after["pending"]:
        raise MigrationError(f"Po migracji nadal oczekują: {after['pending']}")
    return {**after, "backup": str(kopia) if kopia else None, "applied": st["pending"]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.migrate", description="Migracje schematu bazy")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--status", action="store_true")
    g.add_argument("--check", action="store_true", help="kod 3, gdy są migracje do wykonania")
    ap.add_argument("--no-backup", action="store_true", help="SQLite: bez własnej kopii (gdy kopię wykonano tuż wcześniej, np. start.bat)")
    a = ap.parse_args(argv)
    try:
        if a.status or a.check:
            st = status(settings.migration_database_url)
            print(f"Schemat bazy: {st['current'] or '(pusta baza)'}; wersja kodu: {st['head']}; "
                  f"do wykonania: {len(st['pending'])}")
            return 3 if (a.check and st["pending"]) else 0
        r = upgrade(backup=not a.no_backup)
        if r["applied"]:
            print(f"Wykonano migracje: {', '.join(r['applied'])}. Schemat: {r['current']}."
                  + (f" Kopia przed migracją: {r['backup']}" if r["backup"] else ""))
        else:
            print(f"Schemat aktualny ({r['current']}).")
    except Exception as e:  # noqa: BLE001
        print(f"BŁĄD MIGRACJI: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
