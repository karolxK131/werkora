"""Skrypt kopii SQLite → PostgreSQL (etap 2, E2-03/E2-04). Wymaga PostgreSQL; na SQLite pomijany."""

import dataclasses
import sqlite3
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app import backup as B
from app import migrate as M
from app import migrate_sqlite_to_pg as T
from app.config import settings

pytestmark = pytest.mark.skipif(settings.is_sqlite, reason="test wymaga PostgreSQL")


@pytest.fixture()
def source(tmp_path):
    """Baza SQLite po migracjach: dane demo + wersja + oferta + kwota z „ogonem” REAL (H-09)."""
    from app.models import Offer, Project
    from app.seed import ensure_admin, seed_demo
    from app.services.versions import create_version

    f = tmp_path / "zrodlo.db"
    url = f"sqlite:///{f.as_posix()}"
    M.upgrade(url, backup=False)
    eng = create_engine(url)
    with Session(eng) as db:
        from app.seed import seed_globals
        from app.tenants import create_tenant
        from app.tenancy import use_tenant
        seed_globals(db)
        u = ensure_admin(db, "admin@example.com", "Test-Admin-2026")
        t = create_tenant(db, "Firma źródłowa", u, examples=True)
        with use_tenant(db, t.id):
            seed_demo(db, u)
            db.flush()
            p = db.scalar(select(Project).limit(1))
            v = create_version(db, p, "Wersja do porównania", u.id)
            db.add(Offer(project_id=p.id, version_id=v.id, number=f"{p.number}/O1", kind="detailed",
                         currency="PLN", language="pl", net=Decimal(v.totals["net"]),
                         gross=Decimal(v.totals["gross"])))
            db.commit()
    eng.dispose()
    con = sqlite3.connect(f)
    con.execute("UPDATE material_prices SET purchase_price = 12.345678 WHERE id = (SELECT MIN(id) FROM material_prices)")
    con.commit()
    con.close()
    return f


def test_transfer_verified_and_idempotent(source, scratch_db, tmp_path):
    sha = B.sha256(source)
    r = T.transfer(source, scratch_db, tmp_path / "raport", backup_dir=tmp_path / "kopie")
    assert r["ok"], {k: v for k, v in r.items() if k != "engine"}
    assert r["source_unchanged"] and B.sha256(source) == sha
    assert r["engine"]["projects"] >= 1 and r["engine"]["versions"] >= 1 and r["pdf"]["offers_compared"] == 1
    assert all(t["ok"] for t in r["tables"].values())
    d = r["numeric_quantization_differences"]
    assert len(d) == 1 and d[0]["column"] == "purchase_price" and d[0]["postgresql"] == "12.3457"
    assert (tmp_path / "raport" / "migration_report.md").read_text(encoding="utf-8").count("ZGODNE") == 1
    assert list((tmp_path / "kopie").glob("*-przed-kopia-pg.db"))
    # sekwencje ustawione: nowy wiersz nie koliduje z przeniesionymi id
    eng = create_engine(scratch_db)
    with eng.begin() as c:
        from app.models import Client
        tid = c.scalar(text("SELECT id FROM tenants LIMIT 1"))
        new_id = c.scalar(Client.__table__.insert().values(name="Nowy", tenant_id=tid)
                          .returning(Client.__table__.c.id))
        assert new_id > c.scalar(text("SELECT MAX(id) FROM clients WHERE name <> 'Nowy'"))
        c.execute(text("DELETE FROM clients WHERE id = :i"), {"i": new_id})
    eng.dispose()
    again = T.transfer(source, scratch_db, backup_dir=tmp_path / "kopie")
    assert again["status"] == "already_done"


def test_refuses_non_empty_target(source, scratch_db, tmp_path):
    T.transfer(source, scratch_db, backup_dir=tmp_path / "kopie")
    con = sqlite3.connect(source)
    con.execute("UPDATE clients SET name = name || ' (zmiana)'")
    con.commit()
    con.close()
    with pytest.raises(T.TransferError, match="nie jest pusta"):
        T.transfer(source, scratch_db, backup_dir=tmp_path / "kopie")


def test_refuses_production(source, scratch_db, monkeypatch):
    monkeypatch.setattr(T, "settings", dataclasses.replace(settings, app_env="production"))
    with pytest.raises(T.TransferError, match="D-07"):
        T.transfer(source, scratch_db)


def test_refuses_sqlite_target_and_old_schema(source, tmp_path, scratch_db):
    with pytest.raises(T.TransferError, match="PostgreSQL"):
        T.transfer(source, f"sqlite:///{(tmp_path / 'x.db').as_posix()}")
    old = tmp_path / "stara.db"
    M.upgrade(f"sqlite:///{old.as_posix()}", backup=False)
    con = sqlite3.connect(old)
    con.execute("UPDATE alembic_version SET version_num = 'c87f11fb4c82'")
    con.commit()
    con.close()
    with pytest.raises(T.TransferError, match="schemat"):
        T.transfer(old, scratch_db)


def test_verification_detects_tampering(source, scratch_db, tmp_path):
    """Weryfikacja nie jest formalnością: zmiana jednej ceny w bazie docelowej daje NIEZGODNE."""
    T.transfer(source, scratch_db, backup_dir=tmp_path / "kopie")
    dst = create_engine(scratch_db)
    with dst.begin() as c:
        c.execute(text("UPDATE item_components SET unit_cost = unit_cost + 0.01 "
                       "WHERE id = (SELECT MIN(id) FROM item_components WHERE kind = 'material')"))
    src = create_engine(f"sqlite:///file:{source.as_posix()}?mode=ro&uri=true")
    ro = sqlite3.connect(f"file:{source.as_posix()}?mode=ro", uri=True)
    try:
        r = T.verify(src, dst, ro)
    finally:
        ro.close()
        src.dispose()
        dst.dispose()
    assert not r["ok"]
    assert not r["tables"]["item_components"]["ok"]
    assert r["engine"]["projects_different"]
