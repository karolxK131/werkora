"""Migracje schematu jako osobny krok wdrożenia (wzorzec z programu wyceny).

    python -m app.migrate            # alembic upgrade head (z blokadą doradczą PostgreSQL w env.py)
    python -m app.migrate --status   # bieżąca i docelowa wersja
    python -m app.migrate --check    # kod wyjścia 0 = aktualny, 3 = są migracje do wykonania

Aplikacja nigdy nie zmienia schematu przy starcie – tylko sprawdza zgodność (SCHEMA_CHECK).
Kopia bazy przed migracją produkcyjną to krok procedury wdrożenia (pg_dump), nie tego polecenia.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

BACKEND_DIR = Path(__file__).resolve().parents[1]


def alembic_config() -> Config:
    return Config(str(BACKEND_DIR / "alembic.ini"))


def status() -> dict:
    from .core.config import settings
    from .core.db import engine

    script = ScriptDirectory.from_config(alembic_config())
    heads = script.get_heads()
    if len(heads) != 1:
        raise RuntimeError(f"Migracje mają {len(heads)} gałęzie – wymagana dokładnie jedna (heads: {heads})")
    with engine.connect() as conn:
        opts = {"version_table_schema": settings.db_schema} if settings.db_schema else {}
        current = MigrationContext.configure(conn, opts=opts).get_current_revision()
    if current is not None and script.get_revision(current) is None:
        raise RuntimeError(f"Baza jest w wersji {current}, nieznanej temu programowi (cofnięty kod?)")
    pending = [] if current == heads[0] else [r.revision for r in script.iterate_revisions(heads[0], current)]
    return {"current": current, "head": heads[0], "pending": pending}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.migrate")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    st = status()
    if a.status or a.check:
        print(f"bieżąca: {st['current'] or '–'}, docelowa: {st['head']}, do wykonania: {len(st['pending'])}")
        return 3 if (a.check and st["pending"]) else 0
    if not st["pending"]:
        print("Schemat aktualny.")
        return 0
    command.upgrade(alembic_config(), "head")
    print(f"Wykonano migracje: {len(st['pending'])}. Wersja: {st['head']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
