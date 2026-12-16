"""Testy działają na PostgreSQL (ADR-03). Adres: DATABASE_URL (domyślnie lokalna baza kadry_test).

Schemat tworzony z modeli (create_all) na czystej bazie; zgodność migracji z modelami sprawdza CI
(`alembic upgrade head` + `alembic check`).
"""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://kadry@localhost:5432/kadry_test")
os.environ["SECRET_KEY"] = "test-secret-key-for-pytest-only-0123456789"
os.environ["KADRY_NO_DOTENV"] = "1"
os.environ["APP_ENV"] = "test"
os.environ["FRONTEND_DIST"] = "/nonexistent"
os.environ["NBP_FETCH"] = "0"  # bez sieci: kursy wpisujemy w testach
os.environ["FILES_DIR"] = __import__("tempfile").mkdtemp(prefix="kadry-files-")

import bcrypt  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

import app.models  # noqa: E402,F401
from app.core.config import settings  # noqa: E402
from app.core.db import Base, SessionLocal, engine  # noqa: E402
from app.core.permissions import ROLES  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.identity.models import User  # noqa: E402
from app.main import app  # noqa: E402
from app.setup import create_company, ensure_globals  # noqa: E402

PASSWORD = "Test-Haslo-2026!"

# Tylko testy: najniższy koszt bcrypt (produkcja – domyślne 12 rund).
_gensalt = bcrypt.gensalt
bcrypt.gensalt = lambda rounds=4, prefix=b"2b": _gensalt(4, prefix)


def _reset_schema():
    with engine.begin() as conn:
        if settings.db_schema:  # wspólna baza Werkora: czyścimy tylko schemat Czasu pracy, public należy do Wycen
            s = settings.db_schema
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{s}" CASCADE; CREATE SCHEMA "{s}"; '
                              "CREATE EXTENSION IF NOT EXISTS btree_gist SCHEMA public"))
        else:
            conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public; CREATE EXTENSION btree_gist"))
    # checkfirst=False: przy wspólnej bazie PostgreSQL „widzi” też tabele Wycen o tych samych nazwach (public)
    Base.metadata.create_all(engine, checkfirst=False)


@pytest.fixture(autouse=True)
def database():
    """Każdy test na świeżej bazie: firma + po jednym koncie na rolę (hasło PASSWORD, bez wymuszonej zmiany)."""
    _reset_schema()
    with SessionLocal() as db:
        ensure_globals(db)
        company, owner, _ = create_company(db, "Firma Testowa", "owner@firma.pl", "Szef", PASSWORD)
        owner.must_change_password = False
        for role in ROLES:
            if role != "OWNER":
                db.add(User(company_id=company.id, email=f"{role.lower()}@firma.pl", name=role.title(), role=role,
                            password_hash=hash_password(PASSWORD), must_change_password=False))
        db.commit()
    yield


@pytest.fixture(autouse=True)
def no_horizon_limit(monkeypatch):
    """Testy używają stałych dat w przyszłości – limit „kilka tygodni naprzód” włączają tylko testy limitu."""
    from app.worktime import service
    monkeypatch.setattr(service, "MAX_WEEKS_AHEAD", 5000)


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def login(client: TestClient, email: str, password: str = PASSWORD) -> dict:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def role_headers(client: TestClient, role: str) -> dict:
    return login(client, f"{role.lower()}@firma.pl")


@pytest.fixture
def owner(client):
    return role_headers(client, "OWNER")
