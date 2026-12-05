"""Sesje po stronie serwera w cookie HttpOnly + CSRF (etap 4a, E4-01, ADR-005)."""

import dataclasses
import hashlib
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import SessionLocal
from app.main import app
from app.models import User, UserSession
from tests.conftest import make_user

PW = "Moje-Haslo-2026"


@pytest.fixture(scope="module")
def account(client, auth):
    make_user(client, auth, "sesje@example.com", "estimator")
    return "sesje@example.com"


def browser_login(email, pw=PW):
    b = TestClient(app)
    r = b.post("/api/auth/login", data={"username": email, "password": pw})
    assert r.status_code == 200, r.text
    return b, r


def test_login_sets_httponly_cookie_and_csrf(account, monkeypatch):
    from app.routers import auth as R
    monkeypatch.setattr(R, "settings", dataclasses.replace(R.settings, app_env="development"))
    b, r = browser_login(account)
    raw = r.headers.get_list("set-cookie")
    sess = next(c for c in raw if c.startswith("wyceny_session="))
    csrf = next(c for c in raw if c.startswith("wyceny_csrf="))
    assert "HttpOnly" in sess and "samesite=lax" in sess.lower() and "Path=/" in sess
    assert "HttpOnly" not in csrf  # interfejs czyta token CSRF
    assert "access_token" not in r.json()  # poza testami token nie trafia do skryptów strony
    assert r.json()["csrf_token"] == b.cookies["wyceny_csrf"]
    assert b.get("/api/auth/me").status_code == 200  # samo cookie wystarcza do odczytu


def test_session_cookie_secure_in_production(monkeypatch):
    from starlette.responses import Response

    from app import auth as A
    monkeypatch.setattr(A, "settings", dataclasses.replace(A.settings, app_env="production"))
    resp = Response()
    A.set_session_cookies(resp, "t", UserSession(csrf_token="c"))
    assert all("Secure" in c for c in resp.headers.getlist("set-cookie"))


def test_csrf_required_for_cookie_writes_not_for_bearer(account, client):
    b, r = browser_login(account)
    body = {"name": "Klient CSRF"}
    assert b.post("/api/clients", json=body).status_code == 403
    assert b.post("/api/clients", json=body, headers={"X-CSRF-Token": "zly"}).status_code == 403
    ok = b.post("/api/clients", json=body, headers={"X-CSRF-Token": b.cookies["wyceny_csrf"]})
    assert ok.status_code == 200, ok.text
    token = r.json()["access_token"]
    assert client.post("/api/clients", json={"name": "Klient Bearer"},
                       headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_only_hash_of_token_is_stored(account):
    b, r = browser_login(account)
    token = b.cookies["wyceny_session"]
    with SessionLocal() as db:
        s = db.scalar(select(UserSession).where(UserSession.token_hash == hashlib.sha256(token.encode()).hexdigest()))
        assert s is not None and token not in (s.token_hash, s.csrf_token)


def test_logout_invalidates_token_everywhere(account, client):
    b, r = browser_login(account)
    token = r.json()["access_token"]
    out = b.post("/api/auth/logout", headers={"X-CSRF-Token": b.cookies["wyceny_csrf"]})
    assert out.status_code == 200
    assert "wyceny_session" not in b.cookies
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_logout_all_ends_other_sessions(account, client):
    b1, r1 = browser_login(account)
    b2, r2 = browser_login(account)
    r = b1.post("/api/auth/logout-all", headers={"X-CSRF-Token": b1.cookies["wyceny_csrf"]})
    assert r.status_code == 200 and r.json()["ended"] >= 2
    for t in (r1.json()["access_token"], r2.json()["access_token"]):
        assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {t}"}).status_code == 401


def test_password_change_ends_all_sessions_and_issues_new(client, auth):
    make_user(client, auth, "sesje-haslo@example.com", "estimator")
    b1, r1 = browser_login("sesje-haslo@example.com")
    b2, _ = browser_login("sesje-haslo@example.com")
    r = b2.post("/api/auth/change-password", json={"old_password": PW, "new_password": "Inne-Haslo-2027"},
                headers={"X-CSRF-Token": b2.cookies["wyceny_csrf"]})
    assert r.status_code == 200, r.text
    assert b1.get("/api/auth/me").status_code == 401  # inna przeglądarka wylogowana
    assert b2.get("/api/auth/me").status_code == 200  # ta dostała nową sesję


def test_expired_session_refused(account):
    b, _ = browser_login(account)
    h = hashlib.sha256(b.cookies["wyceny_session"].encode()).hexdigest()
    with SessionLocal() as db:
        s = db.scalar(select(UserSession).where(UserSession.token_hash == h))
        s.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
    assert b.get("/api/auth/me").status_code == 401


def test_role_change_by_admin_ends_sessions(client, auth):
    make_user(client, auth, "sesje-rola@example.com", "estimator")
    b, _ = browser_login("sesje-rola@example.com")
    with SessionLocal() as db:
        uid = db.scalar(select(User.id).where(User.email == "sesje-rola@example.com"))
    r = client.put(f"/api/auth/users/{uid}", headers=auth,
                   json={"email": "sesje-rola@example.com", "name": "x", "role": "viewer"})
    assert r.status_code == 200, r.text
    assert b.get("/api/auth/me").status_code == 401


def test_no_credentials_401(client):
    assert client.get("/api/projects").status_code == 401
