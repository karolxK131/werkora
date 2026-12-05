"""Testy tylko dla PostgreSQL (etap 2, E2-01/E2-02). Na SQLite pomijane.

Uruchomienie lokalne: DATABASE_URL=postgresql+psycopg://... python -m pytest tests/test_postgres.py
"""

import threading
import time
import uuid

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url

from app.config import settings

pytestmark = pytest.mark.skipif(settings.is_sqlite, reason="test wymaga PostgreSQL")


@pytest.fixture()
def scratch_db():
    """Osobna, pusta baza na czas testu (wymaga uprawnienia CREATEDB)."""
    base = make_url(settings.database_url)
    name = f"wyceny_scratch_{uuid.uuid4().hex[:8]}"
    admin = create_engine(base.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'CREATE DATABASE "{name}"'))
    url = base.set(database=name).render_as_string(hide_password=False)
    yield url
    with admin.connect() as c:
        c.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    admin.dispose()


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
    assert (jsonb, json_, checks, trgm, tz) == (14, 0, 15, 9, 0)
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

    with SessionLocal() as s:
        pid = s.scalar(select(Project.id).order_by(Project.id).limit(1))
    errors, barrier = [], threading.Barrier(6)

    def worker(i):
        try:
            with SessionLocal() as s:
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
