"""Członkowie firmy: odebranie dostępu, przekazanie właściciela, polecenia operatora (etap 4a, E4-06)."""

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.models import AuditLog, TenantMember, User
from tests.conftest import make_user


def login(client, email, pw="Moje-Haslo-2026"):
    r = client.post("/api/auth/login", data={"username": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def firm(client):
    """Firma E z właścicielem; członkowie dodawani w testach."""
    from app.auth import hash_password
    from app.tenants import create_tenant

    with SessionLocal() as db:
        o = User(email="wlasciciel-e@example.com", name="Właściciel E", role="admin",
                 password_hash=hash_password("Haslo-Firmy-E-1"))
        db.add(o)
        db.flush()
        tid = create_tenant(db, "Firma E (członkowie)", o).id
        db.commit()
    return {"id": tid, "owner": login(client, "wlasciciel-e@example.com", "Haslo-Firmy-E-1")}


def uid_of(email):
    with SessionLocal() as db:
        return db.scalar(select(User.id).where(User.email == email))


def test_remove_member_cuts_access_immediately_and_keeps_account(client, firm):
    h = make_user(client, firm["owner"], "usuwany-e@example.com", "estimator")
    assert client.get("/api/projects", headers=h).status_code == 200
    uid = uid_of("usuwany-e@example.com")
    assert client.delete(f"/api/auth/users/{uid}", headers=firm["owner"]).status_code == 200
    assert client.get("/api/projects", headers=h).status_code == 401
    assert uid_of("usuwany-e@example.com") is None  # 1.7: konto bez firmy dezaktywowane, e-mail zwolniony
    with SessionLocal() as db:
        u = db.get(User, uid)
        assert not u.active and u.email.endswith("@usuniete.invalid")
    assert client.post("/api/auth/login", data={"username": "usuwany-e@example.com", "password": "Moje-Haslo-2026"}
                       ).status_code == 401
    emails = {u["email"] for u in client.get("/api/auth/users", headers=firm["owner"]).json()}
    assert "usuwany-e@example.com" not in emails
    from app.tenancy import use_tenant
    with SessionLocal() as db, use_tenant(db, firm["id"]):
        assert db.scalar(select(AuditLog).where(AuditLog.action == "remove_member", AuditLog.entity_id == uid))
    again = client.post("/api/auth/users", headers=firm["owner"], json={
        "email": "usuwany-e@example.com", "name": "Wraca", "role": "estimator", "password": "Start-Haslo-1"})
    assert again.status_code == 200, again.text


def test_owner_cannot_be_removed_or_deactivated_and_nobody_removes_self(client, firm):
    ha = make_user(client, firm["owner"], "admin-e@example.com", "admin")
    owner_id = uid_of("wlasciciel-e@example.com")
    assert client.delete(f"/api/auth/users/{owner_id}", headers=ha).status_code == 403
    r = client.put(f"/api/auth/users/{owner_id}", headers=ha,
                   json={"email": "wlasciciel-e@example.com", "name": "Właściciel E", "role": "viewer", "active": False})
    assert r.status_code == 403
    r = client.put(f"/api/auth/users/{owner_id}", headers=ha,
                   json={"email": "wlasciciel-e@example.com", "name": "Właściciel E", "role": "viewer"})
    assert r.status_code == 200 and r.json()["tenant_role"] == "owner"  # rola właściciela bez zmian
    assert client.delete(f"/api/auth/users/{uid_of('admin-e@example.com')}", headers=ha).status_code == 400


def test_transfer_owner_only_by_owner_and_swaps_roles(client, firm):
    ha = login(client, "admin-e@example.com")
    admin_id, owner_id = uid_of("admin-e@example.com"), uid_of("wlasciciel-e@example.com")
    assert client.post("/api/tenant/transfer-owner", headers=ha, json={"user_id": admin_id}).status_code == 403
    r = client.post("/api/tenant/transfer-owner", headers=firm["owner"], json={"user_id": admin_id})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        roles = dict(db.execute(select(TenantMember.user_id, TenantMember.role)
                                .where(TenantMember.tenant_id == firm["id"])).all())
    assert roles[admin_id] == "owner" and roles[owner_id] == "admin"
    assert list(roles.values()).count("owner") == 1
    assert client.get("/api/projects", headers=ha).status_code == 401  # sesja nowego właściciela w tej firmie zakończona
    ha = login(client, "admin-e@example.com")
    assert client.post("/api/tenant/transfer-owner", headers=ha, json={"user_id": owner_id}).status_code == 200
    firm["owner"] = login(client, "wlasciciel-e@example.com", "Haslo-Firmy-E-1")  # z powrotem właściciel
    assert client.post("/api/tenant/transfer-owner", headers=firm["owner"],
                       json={"user_id": 999999}).status_code == 404


def test_role_change_ends_sessions_only_in_that_firm(client, auth, firm):
    from tests.conftest import TENANT

    from app.tenants import add_member
    make_user(client, firm["owner"], "dwie-firmy@example.com", "estimator")
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "dwie-firmy@example.com"))
        add_member(db, TENANT["id"], u, "estimator")
        db.commit()
    h_e = login(client, "dwie-firmy@example.com")  # domyślnie pierwsza firma (E)
    h_a = login(client, "dwie-firmy@example.com")
    assert client.post("/api/session/tenant", headers=h_a, json={"tenant_id": str(TENANT["id"])}).status_code == 200
    uid = uid_of("dwie-firmy@example.com")
    r = client.put(f"/api/auth/users/{uid}", headers=firm["owner"],
                   json={"email": "dwie-firmy@example.com", "name": "x", "role": "viewer"})
    assert r.status_code == 200
    assert client.get("/api/auth/me", headers=h_e).status_code == 401
    assert client.get("/api/auth/me", headers=h_a).status_code == 200  # firma A – pracuje dalej


def test_operator_reset_and_unlock(client, firm, capsys):
    from app import passwords
    from app import auth as A
    h = make_user(client, firm["owner"], "operator-reset@example.com", "estimator")
    for _ in range(A.LOGIN_LIMIT_ACCOUNT):
        client.post("/api/auth/login", data={"username": "operator-reset@example.com", "password": "Zle-Haslo-1234"})
    assert passwords.main(["unlock", "--email", "operator-reset@example.com"]) == 0
    assert "5" in capsys.readouterr().out
    assert passwords.main(["reset", "--email", "operator-reset@example.com"]) == 0
    out = capsys.readouterr().out
    pw = out.split(": ", 1)[1].split()[0]
    assert client.get("/api/auth/me", headers=h).status_code == 401  # sesje zakończone
    r = client.post("/api/auth/login", data={"username": "operator-reset@example.com", "password": pw})
    assert r.status_code == 200 and r.json()["user"]["must_change_password"] is True


def test_admin_cannot_set_owner_password(client, firm):
    """Test Werkory 15.12: administrator nie może ustawić hasła właścicielowi (przejęcie konta szefa)."""
    make_user(client, firm["owner"], "admin-haslo-e@example.com", "admin")
    ha = login(client, "admin-haslo-e@example.com")
    owner_id = uid_of("wlasciciel-e@example.com")
    r = client.put(f"/api/auth/users/{owner_id}", headers=ha,
                   json={"email": "wlasciciel-e@example.com", "name": "Właściciel E", "role": "admin",
                         "password": "Przejete-Konto-2026!"})
    assert r.status_code == 403
    assert client.post("/api/auth/login", data={"username": "wlasciciel-e@example.com",
                                                "password": "Przejete-Konto-2026!"}).status_code == 401


@pytest.mark.parametrize("bad", ["niepoprawny-email", "<script>@x.pl", "spacja @firma.pl", "a@@b.pl", "biuro@iskra"])
def test_user_email_format_is_validated(client, firm, bad):
    r = client.post("/api/auth/users", headers=firm["owner"], json={
        "email": bad, "name": "Zły", "role": "viewer", "password": "Start-Haslo-1"})
    assert r.status_code == 422


def test_company_email_format_is_validated(client, firm):
    r = client.put("/api/settings/company", headers=firm["owner"], json={"name": "F", "email": "biuro@@iskra"})
    assert r.status_code == 422
