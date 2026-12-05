"""Migracje jako osobny krok wdrożenia (przegląd etapu 1, pkt 1)."""

import gzip
import shutil
import sqlite3
from pathlib import Path

import pytest

from app import migrate as MG

FIXTURE = Path(__file__).parent / "fixtures" / "baza-0.1.0-demo.sqlite.gz"


def _url(p: Path) -> str:
    return f"sqlite:///{p.as_posix()}"


@pytest.fixture()
def old_db(tmp_path):
    db = tmp_path / "wyceny.db"
    with gzip.open(FIXTURE) as src, db.open("wb") as dst:
        shutil.copyfileobj(src, dst)
    return db


def test_single_head():
    assert len(MG.heads()) == 1


def test_empty_database_upgrade(tmp_path):
    db = tmp_path / "nowa.db"
    st = MG.status(_url(db))
    assert st["current"] is None and st["pending"][-1] == st["head"]
    r = MG.upgrade(_url(db))
    assert r["current"] == r["head"] and r["backup"] is None and not MG.status(_url(db))["pending"]


def test_upgrade_existing_makes_backup_and_is_idempotent(old_db, tmp_path, monkeypatch):
    import dataclasses

    from app import backup as B
    monkeypatch.setattr(B, "settings", dataclasses.replace(B.settings, backup_dir=tmp_path / "kopie"))
    r = MG.upgrade(_url(old_db))
    assert r["applied"] and r["backup"] and Path(r["backup"]).is_file()
    assert B.verify(Path(r["backup"]))["schema_version"] == "12fab7601da0"
    again = MG.upgrade(_url(old_db))
    assert again["applied"] == [] and again["backup"] is None


def test_concurrent_migration_blocked(old_db):
    with MG.sqlite_lock(old_db):
        with pytest.raises(MG.MigrationError, match="w toku"):
            MG.upgrade(_url(old_db), backup=False)
    assert not old_db.with_name(old_db.name + ".migrate.lock").exists()


def test_unknown_revision_refused(old_db):
    con = sqlite3.connect(old_db)
    con.execute("UPDATE alembic_version SET version_num='ffffffffffff'")
    con.commit()
    con.close()
    with pytest.raises(MG.MigrationError, match="nie zna"):
        MG.upgrade(_url(old_db), backup=False)


def test_app_does_not_migrate_on_start():
    src = (Path(__file__).resolve().parents[1] / "app" / "main.py").read_text(encoding="utf-8")
    assert "command.upgrade" not in src and "upgrade(" not in src.replace("def upgrade", "")


def test_health_reports_db(client):
    r = client.get("/api/health")
    from tests.conftest import RLS_MODE
    # tryb RLS: schemat z migracji („current”); pozostałe: create_all bez Alembica („unmanaged”)
    expected = "current" if RLS_MODE else "unmanaged"
    assert r.status_code == 200 and r.json() == {"ok": True, "db": True, "schema": expected}


def test_strict_mode_refuses_outdated_schema(monkeypatch):
    import asyncio
    import dataclasses

    from app import main
    monkeypatch.setattr(main, "cfg", dataclasses.replace(main.cfg, schema_check="strict"))
    monkeypatch.setattr(main, "check_schema", lambda: "outdated")

    async def run():
        async with main.lifespan(main.app):
            pass

    with pytest.raises(RuntimeError, match="app.migrate"):
        asyncio.run(run())
    monkeypatch.setattr(main, "check_schema", lambda: "current")
    asyncio.run(run())


def test_tenant_migration_downgrade_keeps_data(tmp_path):
    """Cofnięcie rewizji firm (jedna firma) zachowuje dane; ponowna migracja daje firmę nr 1 (etap 3a)."""
    import gzip
    import shutil
    import sqlite3

    from alembic import command

    from app import migrate
    db = tmp_path / "baza.db"
    with gzip.open(Path(__file__).parent / "fixtures" / "baza-0.1.0-demo.sqlite.gz") as src, db.open("wb") as dst:
        shutil.copyfileobj(src, dst)
    url = f"sqlite:///{db.as_posix()}"
    cfg = migrate.alembic_config(url)
    command.upgrade(cfg, "head")
    con = sqlite3.connect(db)
    before = con.execute("SELECT COUNT(*), SUM(id) FROM materials").fetchone()
    con.close()
    command.downgrade(cfg, "e2a1b3c4d5f6")
    con = sqlite3.connect(db)
    assert con.execute("SELECT COUNT(*), SUM(id) FROM materials").fetchone() == before
    assert "tenant_id" not in [r[1] for r in con.execute("PRAGMA table_info(materials)")]
    con.close()
    command.upgrade(cfg, "head")
    con = sqlite3.connect(db)
    assert con.execute("SELECT COUNT(*) FROM tenants").fetchone()[0] == 1
    assert con.execute("SELECT COUNT(*) FROM materials WHERE tenant_id IS NULL").fetchone()[0] == 0
    con.close()
