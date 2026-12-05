"""Aktualizacja istniejącej bazy z wersji 0.1.0 (C-03, E1-04, zasada 14).

Plik fixtures/baza-0.1.0-demo.sqlite.gz to baza utworzona kodem MVP 0.1.0 (gałąź main,
commit 47f0388): migracje + seed z danymi DEMO i kontem admin@example.com / Admin12345.
Test sprawdza pełną ścieżkę startu: kopia -> migracje -> dane i sumy bez zmian.
"""

import gzip
import os
import shutil
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import Session

from app import backup as B
from app.models import Project, User
from app.services.estimate import calculate_project

BACKEND = Path(__file__).resolve().parents[1]
FIXTURE = Path(__file__).parent / "fixtures" / "baza-0.1.0-demo.sqlite.gz"


def _alembic(db: Path, *args: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db.as_posix()}", "WYCENY_NO_DOTENV": "1"}
    env.pop("MIGRATION_DATABASE_URL", None)  # CI w trybie RLS ustawia adres właściciela PostgreSQL
    return subprocess.run([sys.executable, "-m", "alembic", *args], cwd=BACKEND, env=env, capture_output=True,
                          text=True)


def test_upgrade_from_0_1_0_keeps_data(tmp_path):
    db = tmp_path / "wyceny.db"
    with gzip.open(FIXTURE) as src, db.open("wb") as dst:
        shutil.copyfileobj(src, dst)
    before = B.fingerprint(db)
    assert before["schema_version"] == "12fab7601da0"

    kopia = B.create("start", source=db, out_dir=tmp_path / "kopie")
    r = _alembic(db, "upgrade", "head")
    assert r.returncode == 0, r.stderr
    r = _alembic(db, "check")
    assert r.returncode == 0, r.stdout + r.stderr

    after = B.fingerprint(db)
    assert after["integrity"] == "ok" and after["schema_version"] != before["schema_version"]
    assert after["project_totals"] == before["project_totals"]
    # istniejące tabele bez zmian liczby wierszy; nowe (etap 3): jedna firma i członkostwo administratora
    assert {k: v for k, v in after["row_counts"].items() if k in before["row_counts"]} == before["row_counts"]
    assert after["row_counts"]["tenants"] == 1 and after["row_counts"]["tenant_members"] == 1

    eng = create_engine(f"sqlite:///{db.as_posix()}")
    assert "must_change_password" in {c["name"] for c in inspect(eng).get_columns("users")}
    from app.models import Tenant, TenantMember
    from app.tenancy import use_tenant
    with Session(eng) as s:
        admin = s.scalar(select(User).where(User.email == "admin@example.com"))
        t = s.scalar(select(Tenant))
        assert s.scalar(select(TenantMember.role).where(TenantMember.user_id == admin.id)) == "owner"
        assert admin.must_change_password is False  # zmiana wymuszana dopiero przy logowaniu znanym hasłem
        with use_tenant(s, t.id):
            for p in s.scalars(select(Project)):
                r, _ = calculate_project(p)
                assert r.net == p.total_net and r.gross == p.total_gross
    eng.dispose()

    # kopia sprzed migracji odtwarza stan 0.1.0
    B.restore(kopia, target=db)
    assert B.fingerprint(db) == before
