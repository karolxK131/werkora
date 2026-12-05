"""Kopia zapasowa i odtwarzanie bazy SQLite (E1-03, C-02).

Użycie (z katalogu backend, aplikacja może działać podczas tworzenia kopii):

    python -m app.backup create [--reason RECZNA]   # spójna kopia + weryfikacja + manifest
    python -m app.backup list                        # lista kopii
    python -m app.backup verify PLIK.db              # sprawdzenie integralności i sumy kontrolnej
    python -m app.backup restore PLIK.db --yes       # odtworzenie (ZATRZYMAJ aplikację)

Kopia powstaje przez API kopii SQLite (spójna także w trakcie pracy aplikacji). Obok pliku
.db zapisywany jest manifest .json: SHA-256, wersja schematu (Alembic), liczby wierszy
w tabelach oraz sumy netto/brutto wszystkich projektów. Odtworzenie najpierw weryfikuje
kopię, potem wykonuje kopię bezpieczeństwa bieżącej bazy („przed-odtworzeniem”), a na
końcu porównuje odtworzoną bazę z manifestem.

Rotacja usuwa wyłącznie najstarsze kopie automatyczne („start”) ponad BACKUP_KEEP.
Kopie ręczne i kopie sprzed odtworzenia nie są usuwane automatycznie.

Archiwum dokumentów (etap 5a): pliki wskazane w tabeli documents kopiowane są do katalogu
``documents`` obok kopii (pliki są niezmienne, więc kolejne kopie dopisują tylko nowe). Manifest
zawiera SHA-256 każdego pliku; odtworzenie przywraca brakujące lub uszkodzone pliki. Bez tego
odtworzenie samej bazy zgubiłoby oryginały wystawionych ofert.

Dla PostgreSQL kopie robi pg_dump / PITR (etap 6), ten moduł obsługuje tylko SQLite.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.engine import make_url

from .config import settings

AUTO_REASONS = {"start"}
NAME_RE = re.compile(r"^wyceny-(\d{8}-\d{6})-([a-z0-9-]+)\.db$")


class BackupError(RuntimeError):
    pass


def db_path(url: str | None = None) -> Path:
    url = url or settings.database_url
    u = make_url(url)
    if not u.drivername.startswith("sqlite"):
        raise BackupError("Ten moduł obsługuje tylko SQLite. Dla PostgreSQL użyj pg_dump (DEPLOYMENT_GUIDE).")
    if not u.database or u.database == ":memory:":
        raise BackupError("Baza SQLite w pamięci nie ma pliku do skopiowania")
    return Path(u.database).resolve()


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _connect_ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)


def fingerprint(path: Path) -> dict:
    """Stan danych do porównania: integralność, schemat, liczby wierszy, sumy projektów."""
    con = _connect_ro(path)
    try:
        integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
        tables = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        counts = {t: con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables}
        version = None
        if "alembic_version" in tables:
            row = con.execute("SELECT version_num FROM alembic_version").fetchone()
            version = row[0] if row else None
        projects = {}
        if "projects" in tables:
            for pid, net, gross in con.execute(
                    "SELECT id, CAST(total_net AS TEXT), CAST(total_gross AS TEXT) FROM projects ORDER BY id"):
                projects[str(pid)] = [net, gross]
        return {"integrity": integrity, "schema_version": version, "row_counts": counts, "project_totals": projects}
    finally:
        con.close()


def _copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(".db.part")
    tmp.unlink(missing_ok=True)
    s = sqlite3.connect(f"file:{src.as_posix()}?mode=ro", uri=True)
    d = sqlite3.connect(tmp)
    try:
        s.backup(d)
    finally:
        d.close()
        s.close()
    tmp.replace(dst)


def _documents_in(db_file: Path) -> dict[str, str]:
    """Pliki dokumentów wskazane w bazie: klucz → SHA-256 (pusty słownik dla bazy sprzed 0.6.0)."""
    con = _connect_ro(db_file)
    try:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='documents'").fetchone():
            return {}
        return dict(con.execute("SELECT storage_key, sha256 FROM documents ORDER BY storage_key"))
    finally:
        con.close()


def _local_documents_dir() -> Path | None:
    return settings.documents_dir if settings.storage_backend == "local" else None


def _copy_documents(docs: dict[str, str], src_dir: Path, dst_dir: Path) -> list[str]:
    """Kopiuje pliki dokumentów ze sprawdzeniem SHA-256; zwraca klucze, których nie dało się skopiować."""
    from .storage import check_key

    problems = []
    for key, digest in docs.items():
        src, dst = src_dir / check_key(key), dst_dir / key
        if dst.is_file() and sha256(dst) == digest:
            continue
        if not src.is_file() or sha256(src) != digest:
            problems.append(key)
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.is_file():  # plik w miejscu docelowym uszkodzony – zostawiamy go obok, nie kasujemy
            dst.replace(dst.with_name(dst.name + ".uszkodzony"))
        tmp = dst.with_name(dst.name + ".part")
        tmp.write_bytes(src.read_bytes())
        tmp.replace(dst)
    return problems


def manifest_path(backup: Path) -> Path:
    return backup.with_suffix(".json")


def create(reason: str = "reczna", source: Path | None = None, out_dir: Path | None = None,
           documents_dir: Path | None = None) -> Path:
    src = source or db_path()
    if not src.is_file():
        raise BackupError(f"Brak pliku bazy: {src}")
    reason = re.sub(r"[^a-z0-9-]+", "-", reason.lower()).strip("-") or "reczna"
    out_dir = out_dir or settings.backup_dir
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    dst = out_dir / f"wyceny-{stamp}-{reason}.db"
    n = 1
    while dst.exists():
        n += 1
        dst = out_dir / f"wyceny-{stamp}-{reason}-{n}.db"
    _copy(src, dst)
    fp = fingerprint(dst)
    if fp["integrity"] != "ok":
        raise BackupError(f"Kopia {dst.name} nie przeszła PRAGMA integrity_check: {fp['integrity']}")
    docs = _documents_in(dst)
    docs_src = documents_dir or _local_documents_dir()
    missing = _copy_documents(docs, docs_src, out_dir / "documents") if docs and docs_src else list(docs)
    manifest = {
        "format": "wyceny-sqlite-backup-1",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "reason": reason,
        "source": str(src),
        "file": dst.name,
        "bytes": dst.stat().st_size,
        "sha256": sha256(dst),
        **fp,
        "documents": docs,
        "documents_missing": missing,
    }
    manifest_path(dst).write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    if reason in AUTO_REASONS:
        rotate(out_dir, settings.backup_keep)
    if missing:
        print(f"UWAGA: {len(missing)} plików dokumentów nie skopiowano (brak lub uszkodzone w magazynie) – "
              "lista w manifeście (documents_missing); sprawdź: python -m app.documents check", file=sys.stderr)
    return dst


def rotate(out_dir: Path, keep: int) -> list[Path]:
    auto = sorted((p for p in out_dir.glob("wyceny-*.db") if (m := NAME_RE.match(p.name)) and
                   m.group(2).split("-")[0] in AUTO_REASONS), key=lambda p: (p.stat().st_mtime_ns, p.name))
    removed = auto[:-keep] if len(auto) > keep else []
    for p in removed:
        p.unlink()
        manifest_path(p).unlink(missing_ok=True)
    return removed


def verify(backup: Path) -> dict:
    if not backup.is_file():
        raise BackupError(f"Brak pliku kopii: {backup}")
    mf = manifest_path(backup)
    if not mf.is_file():
        raise BackupError(f"Brak manifestu {mf.name}: nie da się potwierdzić, że kopia jest kompletna")
    m = json.loads(mf.read_text(encoding="utf-8"))
    if sha256(backup) != m["sha256"]:
        raise BackupError("Suma SHA-256 kopii nie zgadza się z manifestem (plik zmieniony lub uszkodzony)")
    fp = fingerprint(backup)
    if fp["integrity"] != "ok":
        raise BackupError(f"PRAGMA integrity_check: {fp['integrity']}")
    for k in ("schema_version", "row_counts", "project_totals"):
        if fp[k] != m[k]:
            raise BackupError(f"Zawartość kopii różni się od manifestu ({k})")
    skip = set(m.get("documents_missing", []))
    docs_dir = backup.parent / "documents"
    bad = [k for k, d in m.get("documents", {}).items()
           if k not in skip and (not (docs_dir / k).is_file() or sha256(docs_dir / k) != d)]
    if bad:
        raise BackupError(f"Brak lub uszkodzone pliki dokumentów w kopii: {len(bad)} (np. {bad[0]})")
    return m


def restore(backup: Path, target: Path | None = None, documents_dir: Path | None = None) -> tuple[Path | None, dict]:
    """Odtwarza bazę (i brakujące pliki dokumentów) z kopii. Zwraca (kopia bezpieczeństwa bieżącej bazy, manifest)."""
    m = verify(backup)
    target = target or db_path()
    docs_dst = documents_dir or _local_documents_dir()
    safety = None
    if target.is_file():
        safety = create("przed-odtworzeniem", source=target, out_dir=backup.parent, documents_dir=docs_dst)
    tmp = target.with_suffix(".restore.part")
    _copy(backup, tmp)
    for side in ("-wal", "-shm", "-journal"):
        Path(str(target) + side).unlink(missing_ok=True)
    tmp.replace(target)
    fp = fingerprint(target)
    if fp["integrity"] != "ok" or any(fp[k] != m[k] for k in ("schema_version", "row_counts", "project_totals")):
        raise BackupError("Odtworzona baza różni się od kopii. Bieżąca baza przed odtworzeniem: "
                          f"{safety}")
    docs = {k: d for k, d in m.get("documents", {}).items() if k not in set(m.get("documents_missing", []))}
    if docs and docs_dst:
        left = _copy_documents(docs, backup.parent / "documents", docs_dst)
        if left:
            raise BackupError(f"Baza odtworzona, ale {len(left)} plików dokumentów nie udało się przywrócić")
    return safety, m


def list_backups(out_dir: Path | None = None) -> list[dict]:
    out_dir = out_dir or settings.backup_dir
    rows = []
    for p in sorted(out_dir.glob("wyceny-*.db")):
        mf = manifest_path(p)
        m = json.loads(mf.read_text(encoding="utf-8")) if mf.is_file() else {}
        rows.append({"file": p.name, "bytes": p.stat().st_size, "created_at": m.get("created_at"),
                     "reason": m.get("reason"), "projects": len(m.get("project_totals", {})),
                     "manifest": mf.is_file()})
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.backup", description="Kopie zapasowe bazy SQLite")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create", help="utwórz kopię")
    c.add_argument("--reason", default="reczna")
    c.add_argument("--if-exists", action="store_true", help="bez błędu, gdy baza jeszcze nie istnieje")
    sub.add_parser("list", help="lista kopii")
    v = sub.add_parser("verify", help="sprawdź kopię")
    v.add_argument("file", type=Path)
    r = sub.add_parser("restore", help="odtwórz bazę z kopii (zatrzymaj aplikację)")
    r.add_argument("file", type=Path)
    r.add_argument("--yes", action="store_true", help="potwierdzenie odtworzenia")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "create":
            if a.if_exists and not db_path().is_file():
                print("Baza jeszcze nie istnieje – kopia niepotrzebna.")
                return 0
            p = create(a.reason)
            m = json.loads(manifest_path(p).read_text(encoding="utf-8"))
            print(f"Kopia OK: {p} ({len(m['project_totals'])} projektów, schemat {m['schema_version']})")
        elif a.cmd == "list":
            for row in list_backups():
                print(f"{row['file']}  {row['bytes']:>10} B  {row['reason'] or '?':<20} projekty: {row['projects']}"
                      + ("" if row["manifest"] else "  [BRAK MANIFESTU]"))
        elif a.cmd == "verify":
            m = verify(a.file)
            print(f"Kopia poprawna: {a.file.name} ({len(m['project_totals'])} projektów, schemat {m['schema_version']})")
        elif a.cmd == "restore":
            if not a.yes:
                print("Odtworzenie zastąpi bieżącą bazę (najpierw zostanie zrobiona jej kopia). "
                      "Zatrzymaj aplikację i dodaj --yes.")
                return 2
            safety, m = restore(a.file)
            print(f"Odtworzono z {a.file.name}. Poprzednia baza zapisana jako: {safety or '(nie istniała)'}")
    except BackupError as e:
        print(f"BŁĄD: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
