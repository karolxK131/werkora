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
    cookies = resp.headers.getlist("set-cookie")
    assert all("Secure" in c for c in cookies)
    # E7-01 (ASVS 3.3.3): prefiks __Host- – tylko HTTPS, ścieżka /, bez domeny
    assert {c.split("=", 1)[0] for c in cookies} == {"__Host-wyceny_session", "__Host-wyceny_csrf"}
    assert all("Path=/" in c and "Domain" not in c for c in cookies)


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


def test_logout_clears_site_data(account):
    b, _ = browser_login(account)
    r = b.post("/api/auth/logout", headers={"X-CSRF-Token": b.cookies["wyceny_csrf"]})
    assert r.status_code == 200 and "cookies" in r.headers["clear-site-data"]


def test_idle_session_refused(account):
    """E7-01 (ASVS 7.3.1): po okresie bezczynności sesja wygasa (i jest usuwana)."""
    from app import auth as A

    b, _ = browser_login(account)
    h = hashlib.sha256(b.cookies["wyceny_session"].encode()).hexdigest()
    with SessionLocal() as db:
        s = db.scalar(select(UserSession).where(UserSession.token_hash == h))
        s.last_seen_at = datetime.now(timezone.utc) - timedelta(minutes=A.SESSION_IDLE_MINUTES + 1)
        db.commit()
    r = b.get("/api/auth/me")
    assert r.status_code == 401 and "bezczynności" in r.json()["detail"]
    with SessionLocal() as db:
        assert db.scalar(select(UserSession).where(UserSession.token_hash == h)) is None


def test_list_and_end_own_sessions(account):
    """E7-01 (ASVS 7.5.2): użytkownik widzi swoje sesje i kończy wybraną po podaniu hasła."""
    b1, _ = browser_login(account)
    b2, _ = browser_login(account)
    h1 = {"X-CSRF-Token": b1.cookies["wyceny_csrf"]}
    rows = b1.get("/api/auth/sessions").json()
    assert sum(r["current"] for r in rows) == 1 and len(rows) >= 2
    assert all("token" not in k for r in rows for k in r)
    other = next(r for r in rows if not r["current"] and b2.get("/api/auth/me").status_code == 200)
    mine = next(r for r in rows if r["current"])
    assert b1.post(f"/api/auth/sessions/{mine['id']}/end", headers=h1, json={"password": PW}).status_code == 400
    assert b1.post(f"/api/auth/sessions/{other['id']}/end", headers=h1, json={"password": "zle"}).status_code == 400
    ids = [r["id"] for r in rows if not r["current"]]
    for sid in ids:
        assert b1.post(f"/api/auth/sessions/{sid}/end", headers=h1, json={"password": PW}).status_code == 200
    assert b2.get("/api/auth/me").status_code == 401
    assert b1.get("/api/auth/me").status_code == 200


def test_password_recheck_is_rate_limited(client, auth):
    """Test Werkory 15.12: zakończenie sesji z hasłem nie może służyć do zgadywania hasła bez limitu."""
    from app.auth import LOGIN_LIMIT_ACCOUNT
    make_user(client, auth, "sesje-limit@example.com", "estimator")
    b1, _ = browser_login("sesje-limit@example.com")
    b2, _ = browser_login("sesje-limit@example.com")
    h1 = {"X-CSRF-Token": b1.cookies["wyceny_csrf"]}
    other = next(r for r in b1.get("/api/auth/sessions").json() if not r["current"])
    codes = [b1.post(f"/api/auth/sessions/{other['id']}/end", headers=h1, json={"password": "zle"}).status_code
             for _ in range(LOGIN_LIMIT_ACCOUNT + 1)]
    assert codes[-1] == 429
    # po blokadzie nawet poprawne hasło nie przechodzi (ta sama blokada co przy logowaniu)
    assert b1.post(f"/api/auth/sessions/{other['id']}/end", headers=h1, json={"password": PW}).status_code == 429
    from app.models import LoginAttempt
    from sqlalchemy import delete
    with SessionLocal() as db:
        db.execute(delete(LoginAttempt))
        db.commit()
