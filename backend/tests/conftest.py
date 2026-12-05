import os
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

_tmp = tempfile.mkdtemp()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/test.db")
os.environ["SECRET_KEY"] = "test-secret-key-for-pytest-only-0123456789"
os.environ["WYCENY_NO_DOTENV"] = "1"
os.environ.setdefault("APP_ENV", "test")
os.environ["FRONTEND_DIST"] = f"{_tmp}/no-dist"
if os.environ.get("STORAGE_BACKEND", "local") == "local":
    os.environ["DOCUMENTS_DIR"] = f"{_tmp}/documents"  # archiwum ofert testów poza repozytorium

from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import ensure_admin, seed_demo, seed_globals  # noqa: E402

ADMIN = ("admin@example.com", "Test-Admin-2026")


TENANT: dict = {}  # firma testowa nr 1 (id ustawiane w fixture database)

# Tryb RLS (etap 3b, osobne zadanie CI): DATABASE_URL = rola aplikacji (bez BYPASSRLS),
# MIGRATION_DATABASE_URL = właściciel schematu. Schemat powstaje z migracji (z politykami RLS), a cały
# zestaw testów działa rolą aplikacji – tak jak serwer w produkcji.
from app.config import settings as _settings  # noqa: E402

RLS_MODE = not _settings.is_sqlite and _settings.migration_database_url != _settings.database_url


def _schema_via_migrations_with_app_role():
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url

    from app import db_roles, migrate

    app_url = make_url(_settings.database_url)
    owner = create_engine(_settings.migration_database_url)
    with owner.begin() as c:
        c.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        c.execute(text("CREATE SCHEMA public"))
    migrate.upgrade(_settings.migration_database_url)
    with owner.begin() as c:
        db_roles.provision(c, app_url.username, app_url.password)
    owner.dispose()
    with engine.connect() as c:
        problems = db_roles.problems(c)
    assert problems == [], f"tryb RLS: rola aplikacji omija izolację: {problems}"


@pytest.fixture(scope="session", autouse=True)
def database():
    from app.tenants import create_tenant
    from app.tenancy import use_tenant

    if _settings.storage_backend == "s3":  # CI: magazyn zgodny z S3 w kontenerze (SeaweedFS)
        from app.storage import get_storage

        st = get_storage()
        try:
            st.client.head_bucket(Bucket=st.bucket)
        except Exception:
            st.client.create_bucket(Bucket=st.bucket)
    if RLS_MODE:
        _schema_via_migrations_with_app_role()
    else:
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
    db = SessionLocal()
    seed_globals(db)
    u = ensure_admin(db, *ADMIN)
    t = create_tenant(db, "Firma testowa", u, examples=True)
    TENANT["id"] = t.id
    with use_tenant(db, t.id):
        seed_demo(db, u)
    db.commit()
    db.close()
    yield


class HeaderClient(TestClient):
    """Klient testów z nagłówkiem Bearer: nie przechowuje cookie sesji (inaczej jeden wspólny klient
    „pamiętałby” ostatnie logowanie). Testy cookie i CSRF używają zwykłego TestClient (test_sessions.py)."""

    def request(self, *args, **kwargs):
        r = super().request(*args, **kwargs)
        self.cookies.clear()
        return r


@pytest.fixture(scope="session")
def client():
    return HeaderClient(app)


@pytest.fixture(scope="session")
def auth(client):
    r = client.post("/api/auth/login", data={"username": ADMIN[0], "password": ADMIN[1]})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def db():
    """Sesja w kontekście firmy testowej nr 1 (filtr firmy jak w żądaniu API)."""
    from app.tenancy import set_tenant

    s = SessionLocal()
    set_tenant(s, TENANT["id"])
    yield s
    s.close()


def make_user(client, auth, email: str, role: str) -> dict:
    """Konto o danej roli po wymuszonej zmianie hasła; zwraca nagłówki autoryzacji."""
    start, final = "Start-Haslo-1", "Moje-Haslo-2026"
    r = client.post("/api/auth/users", headers=auth, json={"email": email, "name": role, "role": role,
                                                          "password": start})
    pw = start if r.status_code == 200 else final
    t = client.post("/api/auth/login", data={"username": email, "password": pw}).json()
    h = {"Authorization": f"Bearer {t['access_token']}"}
    if t["user"]["must_change_password"]:
        r = client.post("/api/auth/change-password", headers=h, json={"old_password": start, "new_password": final})
        assert r.status_code == 200
        h = {"Authorization": f"Bearer {r.json()['access_token']}"}  # stary token unieważniony
    return h


@pytest.fixture(scope="session")
def viewer(client, auth):
    return make_user(client, auth, "viewer-fixture@example.com", "viewer")


@pytest.fixture()
def de_enabled(monkeypatch):
    """Włącza rynek DE na czas testu (kod DE/EUR zostaje i nadal musi działać – D-02 a)."""
    import dataclasses

    from app import markets

    monkeypatch.setattr(markets, "settings", dataclasses.replace(markets.settings, enabled_markets=("PL", "DE")))


@pytest.fixture()
def scratch_db():
    """Osobna, pusta baza PostgreSQL na czas testu (wymaga uprawnienia CREATEDB); na SQLite pomija test."""
    import uuid

    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url

    from app.config import settings
    if settings.is_sqlite:
        pytest.skip("test wymaga PostgreSQL")
    base = make_url(settings.migration_database_url)  # rola właściciela (w CI z RLS rola aplikacji nie ma CREATEDB)
    name = f"wyceny_scratch_{uuid.uuid4().hex[:8]}"
    admin = create_engine(base.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'CREATE DATABASE "{name}"'))
    yield base.set(database=name).render_as_string(hide_password=False)
    with admin.connect() as c:
        c.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    admin.dispose()


@pytest.fixture(autouse=True)
def _reset_login_attempts():
    """Limit prób logowania liczy po adresie, a wszystkie testy mają ten sam adres (testclient):
    po każdym teście czyścimy próby, żeby testy nie blokowały się nawzajem (etap 4a)."""
    yield
    from sqlalchemy import delete

    from app.models import LoginAttempt
    with SessionLocal() as s:
        s.execute(delete(LoginAttempt))
        s.commit()
