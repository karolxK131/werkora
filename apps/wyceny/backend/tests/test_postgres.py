"""Testy tylko dla PostgreSQL (etap 2, E2-01/E2-02). Na SQLite pomijane.

Uruchomienie lokalne: DATABASE_URL=postgresql+psycopg://... python -m pytest tests/test_postgres.py
"""

import threading
import time

import pytest
from sqlalchemy import create_engine, select, text

from app.config import settings

pytestmark = pytest.mark.skipif(settings.is_sqlite, reason="test wymaga PostgreSQL")


def test_migrations_on_empty_postgres(scratch_db):
    from app import migrate
    r = migrate.upgrade(scratch_db)
    assert not r["pending"] and r["backup"] is None
    eng = create_engine(scratch_db)
    with eng.connect() as c:
        jsonb = c.scalar(text("SELECT count(*) FROM information_schema.columns WHERE data_type = 'jsonb'"))
        json_ = c.scalar(text("SELECT count(*) FROM information_schema.columns WHERE data_type = 'json'"))
        checks = c.scalar(text("SELECT count(*) FROM pg_constraint WHERE contype = 'c' AND conname LIKE 'ck\\_%'"))
        trgm = c.scalar(text("SELECT count(*) FROM pg_indexes WHERE indexname LIKE 'ix\\_trgm\\_%'"))
        tz = c.scalar(text("SELECT count(*) FROM information_schema.columns "
                           "WHERE data_type = 'timestamp without time zone' AND table_schema = 'public'"))
    eng.dispose()
    assert (jsonb, json_, checks, trgm, tz) == (19, 0, 22, 9, 0)  # + ck_site_report_materials_quantity, ck_site_report_labor_hours; + documents.meta, offers.options, assembly_versions.data, settings_changes.old_value/new_value, ck_documents_size, ck_project_versions_status, Werkora: ck_tenant_modules_module, ck_member_module_roles_module
    # model = schemat (bez różnic poza indeksami trigramowymi, celowo poza modelem)
    from alembic import command
    command.check(migrate.alembic_config(scratch_db))


def test_migration_waits_for_advisory_lock(scratch_db):
    """Druga migracja czeka, aż pierwsza zwolni blokadę (migrations/env.py)."""
    from app import migrate
    holder = create_engine(scratch_db).connect()
    holder.execute(text("SELECT pg_advisory_lock(724391001)"))
    done = threading.Event()
    errors = []

    def run():
        try:
            migrate.upgrade(scratch_db)
        except Exception as e:  # noqa: BLE001
            errors.append(e)
        done.set()

    t = threading.Thread(target=run)
    t.start()
    time.sleep(2)
    assert not done.is_set(), "migracja nie czekała na blokadę"
    holder.execute(text("SELECT pg_advisory_unlock(724391001)"))
    holder.close()
    t.join(60)
    assert done.is_set() and not errors, errors
    assert not migrate.status(scratch_db)["pending"]


def test_concurrent_versions_get_unique_numbers():
    """Równoległe zapisy wersji tego samego projektu nie dostają tego samego numeru (blokada wiersza)."""
    from app.db import SessionLocal
    from app.models import Project, ProjectVersion
    from app.services.versions import create_version

    from app.tenancy import set_tenant
    from tests.conftest import TENANT

    with SessionLocal() as s:
        set_tenant(s, TENANT["id"])
        pid = s.scalar(select(Project.id).order_by(Project.id).limit(1))
    errors, barrier = [], threading.Barrier(6)

    def worker(i):
        try:
            with SessionLocal() as s:
                set_tenant(s, TENANT["id"])
                p = s.get(Project, pid)
                barrier.wait()
                create_version(s, p, f"równolegle {i}", None)
                s.commit()
        except Exception as e:  # noqa: BLE001
            errors.append(e)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    assert not errors, errors
    with SessionLocal() as s:
        set_tenant(s, TENANT["id"])
        nums = s.scalars(select(ProjectVersion.number).where(ProjectVersion.project_id == pid,
                                                             ProjectVersion.label.like("równolegle %"))).all()
    assert len(nums) == 6 and len(set(nums)) == 6


def test_concurrent_project_numbers_unique(client, auth):
    """Równoległe zakładanie projektów daje różne numery (blokada wiersza ustawień firmy)."""
    from concurrent.futures import ThreadPoolExecutor

    def make(i):
        return client.post("/api/projects", headers=auth, json={"name": f"Równoległy {i}"})

    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(make, range(6)))
    assert all(r.status_code == 200 for r in res), [r.text for r in res if r.status_code != 200]
    numbers = [r.json()["number"] for r in res]
    assert len(set(numbers)) == 6


def test_tenant_migration_fills_existing_data(scratch_db):
    """Rewizja firm na bazie z danymi (PostgreSQL): firma nr 1, członkostwa, tenant_id wszędzie (etap 3a)."""
    from alembic import command

    from app import migrate
    cfg = migrate.alembic_config(scratch_db)
    command.upgrade(cfg, "e2a1b3c4d5f6")
    eng = create_engine(scratch_db)
    with eng.begin() as c:
        c.execute(text("INSERT INTO users (email, name, password_hash, role, active, must_change_password, "
                       "token_version, created_at, updated_at) VALUES "
                       "('a@x.pl','A','h','admin',true,false,0,now(),now()),"
                       "('b@x.pl','B','h','admin',true,false,0,now(),now()),"
                       "('c@x.pl','C','h','viewer',false,false,0,now(),now())"))
        c.execute(text("INSERT INTO company_settings (name, address, tax_id, email, phone, website, bank_account, "
                       "offer_color, offer_validity_days, payment_terms, warranty_terms, exclusions, offer_footer, "
                       "signature_name, project_number_prefix, default_surcharges, crew_size, hours_per_day, "
                       "created_at, updated_at) VALUES ('Elektro Kowalski','','','','','','','#000000',30,'','','',"
                       "'','','W','[]',2,8,now(),now())"))
        c.execute(text("INSERT INTO difficulty_factors (code, name, kind, multiplier, sort, is_demo) "
                       "VALUES ('standard','Standard','level',1,0,false)"))
    command.upgrade(cfg, "head")
    with eng.connect() as c:
        assert c.scalar(text("SELECT name FROM tenants")) == "Elektro Kowalski"
        roles = c.execute(text("SELECT u.email, m.role, m.active FROM tenant_members m JOIN users u "
                               "ON u.id = m.user_id ORDER BY u.email")).all()
        assert [tuple(r) for r in roles] == [("a@x.pl", "owner", True), ("b@x.pl", "admin", True),
                                            ("c@x.pl", "employee", False)]
        for t in ("company_settings", "difficulty_factors"):
            assert c.scalar(text(f"SELECT COUNT(*) FROM {t} WHERE tenant_id IS NULL")) == 0
    eng.dispose()
    command.check(cfg)
