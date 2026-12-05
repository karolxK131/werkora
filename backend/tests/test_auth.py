from app.core.db import SessionLocal
from app.identity.models import User
from tests.conftest import PASSWORD, login


def test_login_and_me(client):
    h = login(client, "owner@firma.pl")
    r = client.get("/api/v1/me", headers=h)
    assert r.status_code == 200
    body = r.json()
    assert body["role"] == "OWNER" and "pay.view" in body["permissions"]
    assert body["company_name"] == "Firma Testowa"
    assert "password_hash" not in body


def test_login_wrong_password_and_case_insensitive_email(client):
    r = client.post("/api/v1/auth/login", json={"email": "owner@firma.pl", "password": "zle-haslo-123"})
    assert r.status_code == 401
    r = client.post("/api/v1/auth/login", json={"email": " OWNER@Firma.pl ", "password": PASSWORD})
    assert r.status_code == 200


def test_login_rate_limit(client):
    for _ in range(5):
        client.post("/api/v1/auth/login", json={"email": "owner@firma.pl", "password": "zle-haslo-123"})
    r = client.post("/api/v1/auth/login", json={"email": "owner@firma.pl", "password": PASSWORD})
    assert r.status_code == 429


def test_inactive_user_cannot_login(client):
    with SessionLocal() as db:
        u = db.query(User).filter_by(email="employee@firma.pl").one()
        u.active = False
        db.commit()
    r = client.post("/api/v1/auth/login", json={"email": "employee@firma.pl", "password": PASSWORD})
    assert r.status_code == 401


def test_cookie_session_requires_csrf(client):
    r = client.post("/api/v1/auth/login", json={"email": "owner@firma.pl", "password": PASSWORD})
    csrf = r.json()["csrf_token"]
    assert client.cookies.get("kadry_session")
    assert client.get("/api/v1/me").status_code == 200  # odczyt z cookie bez CSRF
    assert client.post("/api/v1/auth/logout-all").status_code == 403  # zapis bez nagłówka
    assert client.post("/api/v1/auth/logout-all", headers={"X-CSRF-Token": "zly"}).status_code == 403
    assert client.post("/api/v1/auth/logout-all", headers={"X-CSRF-Token": csrf}).status_code == 200


def test_logout_invalidates_token(client):
    h = login(client, "owner@firma.pl")
    assert client.post("/api/v1/auth/logout", headers=h).status_code == 200
    assert client.get("/api/v1/me", headers=h).status_code == 401


def test_forced_password_change(client):
    with SessionLocal() as db:
        db.query(User).filter_by(email="employee@firma.pl").one().must_change_password = True
        db.commit()
    h = login(client, "employee@firma.pl")
    assert client.get("/api/v1/me", headers=h).status_code == 200
    r = client.get("/api/v1/org/company", headers=h)
    assert r.status_code == 403 and "zmiana hasła" in r.json()["detail"]
    weak = client.post("/api/v1/auth/change-password", headers=h,
                       json={"current_password": PASSWORD, "new_password": "krotkie"})
    assert weak.status_code == 422
    r = client.post("/api/v1/auth/change-password", headers=h,
                    json={"current_password": PASSWORD, "new_password": "Nowe-Haslo-Pracownika-9"})
    assert r.status_code == 200
    assert client.get("/api/v1/me", headers=h).status_code == 401  # stare sesje zakończone
    h2 = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/v1/org/company", headers=h2).status_code == 200


def test_password_policy():
    from app.core.security import generate_password, password_problem

    assert password_problem("password1234") is not None
    assert password_problem("abcdefghijkl") is not None
    assert password_problem("Jan.kowalski-2026", "jan.kowalski@firma.pl") is not None
    assert password_problem(generate_password()) is None
