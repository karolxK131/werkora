"""Hasła startowe i wymuszona zmiana hasła (E1-05, H-04)."""

import pytest

from app.auth import hash_password, password_problem
from app.models import User


def _login(client, email, pw):
    r = client.post("/api/auth/login", data={"username": email, "password": pw})
    assert r.status_code == 200, r.text
    return r.json(), {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def legacy_admin(db):
    """Konto z hasłem z dawnego start.bat (stan instalacji sprzed etapu 1)."""
    u = User(email="legacy@example.com", name="Stary admin", role="admin", password_hash=hash_password("Admin12345"))
    db.add(u)
    db.commit()
    yield u
    db.get(User, u.id).active = False  # dziennik operacji wskazuje na konto – nie usuwamy
    db.commit()


def test_known_default_password_forces_change(client, legacy_admin):
    body, h = _login(client, "legacy@example.com", "Admin12345")
    assert body["user"]["must_change_password"] is True
    assert client.get("/api/auth/me", headers=h).json()["must_change_password"] is True
    r = client.get("/api/projects", headers=h)
    assert r.status_code == 403 and "zmiana hasła" in r.json()["detail"]
    # znanego hasła nie da się ustawić ponownie, za krótkie też nie
    for bad in ("Admin12345", "krotkie1", "tylkolitery", "1234567890123"):
        r = client.post("/api/auth/change-password", headers=h, json={"old_password": "Admin12345",
                                                                      "new_password": bad})
        assert r.status_code == 400, bad
    r = client.post("/api/auth/change-password", headers=h, json={"old_password": "Admin12345",
                                                                  "new_password": "Nowe-Haslo-2026"})
    assert r.status_code == 200
    assert client.get("/api/projects", headers=h).status_code == 200
    assert client.post("/api/auth/login", data={"username": "legacy@example.com",
                                                "password": "Admin12345"}).status_code == 401


def test_admin_reset_forces_change_for_other_user(client, auth, db):
    r = client.post("/api/auth/users", headers=auth, json={"email": "reset@example.com", "name": "R",
                                                          "role": "estimator", "password": "Start-1234"})
    assert r.status_code == 200 and r.json()["must_change_password"] is True
    uid = r.json()["id"]
    assert client.post("/api/auth/users", headers=auth, json={"email": "weak@example.com", "name": "W",
                                                             "role": "estimator", "password": "Admin12345"}
                       ).status_code == 422
    u = db.get(User, uid)
    u.must_change_password = False
    db.commit()
    r = client.put(f"/api/auth/users/{uid}", headers=auth, json={"email": "reset@example.com", "name": "R",
                                                                "role": "estimator", "password": "Reset-5678"})
    assert r.status_code == 200 and r.json()["must_change_password"] is True


def test_password_rules():
    assert password_problem("Dobre-Haslo-1") is None
    assert password_problem("Admin12345")
    assert password_problem("abc")


def test_seed_generated_password_is_strong():
    from app.seed import generate_password
    pws = {generate_password() for _ in range(20)}
    assert len(pws) == 20 and all(password_problem(p) is None for p in pws)
