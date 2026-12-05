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

from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import ensure_admin, seed_base, seed_demo  # noqa: E402

ADMIN = ("admin@example.com", "Test-Admin-2026")


@pytest.fixture(scope="session", autouse=True)
def database():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    db = SessionLocal()
    seed_base(db)
    u = ensure_admin(db, *ADMIN)
    seed_demo(db, u)
    db.commit()
    db.close()
    yield


@pytest.fixture(scope="session")
def client():
    return TestClient(app)


@pytest.fixture(scope="session")
def auth(client):
    r = client.post("/api/auth/login", data={"username": ADMIN[0], "password": ADMIN[1]})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def db():
    s = SessionLocal()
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
    base = make_url(settings.database_url)
    name = f"wyceny_scratch_{uuid.uuid4().hex[:8]}"
    admin = create_engine(base.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'CREATE DATABASE "{name}"'))
    yield base.set(database=name).render_as_string(hide_password=False)
    with admin.connect() as c:
        c.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    admin.dispose()
