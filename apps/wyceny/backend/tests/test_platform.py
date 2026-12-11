"""Werkora (krok 2): moduły firmy, role w modułach, przełącznik modułów i blokada Wycen bez licencji."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.models import TenantModule, User
from app.platform import NO_ESTIMATE_MODULE, NO_ESTIMATE_ROLE, main, set_module
from tests.conftest import make_user


def login(client, email, pw="Moje-Haslo-2026"):
    r = client.post("/api/auth/login", data={"username": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def firm(client):
    """Firma W (Werkora) z właścicielem."""
    from app.auth import hash_password
    from app.tenants import create_tenant

    with SessionLocal() as db:
        o = User(email="wlasciciel-w@example.com", name="Właściciel W", role="admin",
                 password_hash=hash_password("Haslo-Firmy-W-1"))
        db.add(o)
        db.flush()
        tid = create_tenant(db, "Firma W (moduły)", o).id
        db.commit()
    return {"id": tid, "owner": login(client, "wlasciciel-w@example.com", "Haslo-Firmy-W-1")}


def codes(client, h):
    r = client.get("/api/platform/me", headers=h)
    assert r.status_code == 200, r.text
    return [m["code"] for m in r.json()["modules"]]


def uid_of(email):
    with SessionLocal() as db:
        return db.scalar(select(User.id).where(User.email == email))


def enable(tid, module, active=True, until=None):
    with SessionLocal() as db:
        set_module(db, tid, module, active, until)
        db.commit()


def test_new_firm_has_estimate_only_and_me_describes_modules(client, firm):
    r = client.get("/api/platform/me", headers=firm["owner"])
    assert r.status_code == 200
    body = r.json()
    assert body["tenant"]["name"] == "Firma W (moduły)" and body["tenant"]["role"] == "owner"
    assert body["modules"] == [{"code": "ESTIMATE", "name": "Wyceny", "path": "/", "color": "#B45309",
                                "role": "owner"}]


def test_operator_enables_modules_in_switcher_order(client, firm):
    enable(firm["id"], "PROJECTS")
    enable(firm["id"], "TIME")
    assert codes(client, firm["owner"]) == ["TIME", "ESTIMATE", "PROJECTS"]


def test_member_without_estimate_role_is_blocked_from_estimate_routes(client, firm):
    h = make_user(client, firm["owner"], "monter-w@example.com", "none")
    assert codes(client, h) == []
    r = client.get("/api/projects", headers=h)
    assert r.status_code == 403 and r.json()["detail"] == NO_ESTIMATE_ROLE
    assert client.get("/api/auth/me", headers=h).status_code == 200
    uid = uid_of("monter-w@example.com")
    r = client.put(f"/api/platform/members/{uid}/modules", headers=firm["owner"],
                   json={"module": "TIME", "role": "employee"})
    assert r.status_code == 200, r.text
    me = client.get("/api/platform/me", headers=h).json()
    assert [(m["code"], m["role"]) for m in me["modules"]] == [("TIME", "employee")]
    members = client.get("/api/platform/members", headers=firm["owner"]).json()
    row = next(m for m in members["members"] if m["email"] == "monter-w@example.com")
    assert row["tenant_role"] == "member" and row["modules"] == {"TIME": "employee"}
    r = client.put(f"/api/platform/members/{uid}/modules", headers=firm["owner"],
                   json={"module": "TIME", "role": None})
    assert r.status_code == 200
    assert codes(client, h) == []


def test_estimator_sees_estimate_and_granted_modules(client, firm):
    h = make_user(client, firm["owner"], "kosztorysant-w@example.com", "estimator")
    assert codes(client, h) == ["ESTIMATE"]
    uid = uid_of("kosztorysant-w@example.com")
    assert client.put(f"/api/platform/members/{uid}/modules", headers=firm["owner"],
                      json={"module": "PROJECTS", "role": "designer"}).status_code == 200
    assert codes(client, h) == ["ESTIMATE", "PROJECTS"]
    assert client.get("/api/projects", headers=h).status_code == 200


def test_module_role_validation_and_permissions(client, firm):
    uid = uid_of("kosztorysant-w@example.com")
    h = login(client, "kosztorysant-w@example.com")
    url = f"/api/platform/members/{uid}/modules"
    assert client.put(url, headers=firm["owner"], json={"module": "TIME", "role": "szef"}).status_code == 400
    assert client.put(url, headers=firm["owner"], json={"module": "ESTIMATE", "role": "employee"}).status_code == 400
    assert client.put(url, headers=h, json={"module": "TIME", "role": "admin"}).status_code == 403
    assert client.get("/api/platform/members", headers=h).status_code == 403
    assert client.put("/api/platform/members/999999/modules", headers=firm["owner"],
                      json={"module": "TIME", "role": "employee"}).status_code == 404


def test_expired_or_disabled_estimate_blocks_estimate_routes_but_not_account(client, firm):
    past = datetime.now(timezone.utc) - timedelta(days=1)
    enable(firm["id"], "ESTIMATE", True, past)
    r = client.get("/api/projects", headers=firm["owner"])
    assert r.status_code == 403 and r.json()["detail"] == NO_ESTIMATE_MODULE
    assert "ESTIMATE" not in codes(client, firm["owner"])
    assert client.get("/api/auth/me", headers=firm["owner"]).status_code == 200
    enable(firm["id"], "ESTIMATE", False)
    assert client.get("/api/projects", headers=firm["owner"]).status_code == 403
    enable(firm["id"], "ESTIMATE", True, datetime.now(timezone.utc) + timedelta(days=30))
    assert client.get("/api/projects", headers=firm["owner"]).status_code == 200


def test_module_not_owned_cannot_get_roles(client, firm):
    enable(firm["id"], "PROJECTS", False)
    uid = uid_of("kosztorysant-w@example.com")
    r = client.put(f"/api/platform/members/{uid}/modules", headers=firm["owner"],
                   json={"module": "PROJECTS", "role": "viewer"})
    assert r.status_code == 400
    enable(firm["id"], "PROJECTS")


def test_operator_cli(firm, capsys):
    assert main(["enable", "--tenant", str(firm["id"]), "--module", "TIME", "--until", "2099-01-01"]) == 0
    assert main(["list", "--tenant", str(firm["id"])]) == 0
    assert main(["firms"]) == 0
    out = capsys.readouterr().out
    assert "TIME: aktywny do 2099-01-01" in out
    assert str(firm["id"]) in out
    assert main(["disable", "--tenant", "00000000-0000-0000-0000-000000000000", "--module", "TIME"]) == 2
    with SessionLocal() as db:
        from app.tenancy import use_tenant
        with use_tenant(db, firm["id"]):
            assert db.scalar(select(TenantModule).where(TenantModule.module == "TIME")).active
