"""Firmy (etap 3a): kontekst firmy, izolacja w aplikacji, przełączanie, biblioteka startowa.

Generowane testy wszystkich tras i RLS w bazie – etap 3b (E3-06, E3-04)."""

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.models import Client, CompanySettings, LaborNorm, LaborTrade, Material, MaterialPrice, Project
from app.tenancy import TenantContextError, use_tenant
from tests.conftest import ADMIN, TENANT


def _login(client, email, pw):
    r = client.post("/api/auth/login", data={"username": email, "password": pw})
    assert r.status_code == 200, r.text
    return r.json(), {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def second(client):
    """Druga firma: właściciel B (tylko firma B) oraz administrator testowy dołączony też do B."""
    from app.auth import hash_password
    from app.models import User
    from app.tenants import add_member, create_tenant

    with SessionLocal() as db:
        b = User(email="wlasciciel-b@example.com", name="Właściciel B", role="admin",
                 password_hash=hash_password("Haslo-Firmy-B-1"))
        db.add(b)
        db.flush()
        t = create_tenant(db, "Firma B", b)
        admin = db.scalar(select(User).where(User.email == ADMIN[0]))
        add_member(db, t.id, admin, "estimator")
        db.commit()
        tid = t.id
    _, hb = _login(client, "wlasciciel-b@example.com", "Haslo-Firmy-B-1")
    return {"id": tid, "h": hb}


def test_query_without_tenant_is_refused():
    with SessionLocal() as db:
        with pytest.raises(TenantContextError):
            db.scalars(select(Project)).all()
        with pytest.raises(TenantContextError):
            db.add(Client(name="bez firmy"))
            db.flush()


def test_new_tenant_starter_library_has_no_prices_or_examples(second):
    with SessionLocal() as db, use_tenant(db, second["id"]):
        assert db.scalar(select(CompanySettings)).name == "Firma B"
        assert db.scalars(select(Material)).all() == []
        assert db.scalars(select(LaborNorm)).all() == []
        assert db.scalars(select(MaterialPrice)).all() == []
        trades = db.scalars(select(LaborTrade)).all()
        assert trades and all(t.hourly_rate == 0 for t in trades)


def test_data_of_other_tenant_is_invisible(client, auth, second):
    hb = second["h"]
    projects_a = client.get("/api/projects", headers=auth).json()
    assert projects_a, "firma testowa ma projekt demo"
    pid = projects_a[0]["id"] if isinstance(projects_a, list) else projects_a["items"][0]["id"]
    # firma B nie widzi projektu, klientów ani materiałów firmy A; odczyt po id = 404
    assert client.get(f"/api/projects/{pid}", headers=hb).status_code == 404
    lst = client.get("/api/projects", headers=hb).json()
    assert (lst if isinstance(lst, list) else lst["items"]) == []
    assert client.get("/api/materials", headers=hb).json()["total"] == 0
    assert client.get("/api/clients", headers=hb).json() == []
    # zmiana/usunięcie cudzego zasobu = 404, dane nietknięte
    assert client.patch(f"/api/projects/{pid}", headers=hb, json={"name": "przejęty"}).status_code == 404
    assert client.delete(f"/api/projects/{pid}", headers=hb).status_code == 404
    assert client.get(f"/api/projects/{pid}", headers=auth).json()["name"] != "przejęty"


def test_same_codes_allowed_in_two_tenants(client, auth, second):
    body = {"code": "WSPOLNY-1", "name": "Kod w dwóch firmach"}
    assert client.post("/api/materials", headers=auth, json=body).status_code == 200
    assert client.post("/api/materials", headers=second["h"], json=body).status_code == 200
    ra = client.post("/api/projects", headers=auth, json={"name": "Projekt A"}).json()
    rb = client.post("/api/projects", headers=second["h"], json={"name": "Projekt B"}).json()
    assert rb["number"].endswith("/001")  # numeracja liczona osobno w każdej firmie
    assert ra["id"] != rb["id"]


def test_switch_tenant_and_membership_check(client, second):
    body, h = _login(client, *ADMIN)
    ids = {t["id"] for t in body["user"]["tenants"]}
    assert {str(TENANT["id"]), str(second["id"])} <= ids
    assert body["user"]["tenant_id"] == str(TENANT["id"])  # pierwsza firma domyślnie
    r = client.post("/api/session/tenant", headers=h, json={"tenant_id": str(second["id"])})
    assert r.status_code == 200 and r.json()["user"]["tenant_role"] == "estimator"
    hb = h  # etap 4a: zmiana firmy w tej samej sesji (bez nowego tokenu)
    assert client.get("/api/auth/me", headers=hb).json()["tenant_id"] == str(second["id"])
    # w firmie B administrator testowy jest tylko kosztorysantem – brak dostępu do ustawień firmy
    assert client.put("/api/settings/company", headers=hb, json={}).status_code == 403
    # przełączenie na firmę bez członkostwa = 404
    assert client.post("/api/session/tenant", headers=h,
                       json={"tenant_id": "00000000-0000-0000-0000-000000000000"}).status_code == 404
    assert client.get("/api/auth/me", headers=h).json()["tenant_id"] == str(second["id"])  # bez zmiany


def test_removed_membership_blocks_token_immediately(client, second):
    from app.models import TenantMember, User
    body, h = _login(client, *ADMIN)
    assert client.post("/api/session/tenant", headers=h, json={"tenant_id": str(second["id"])}).status_code == 200
    hb = h
    with SessionLocal() as db:
        uid = db.scalar(select(User.id).where(User.email == ADMIN[0]))
        m = db.scalar(select(TenantMember).where(TenantMember.user_id == uid, TenantMember.tenant_id == second["id"]))
        m.active = False
        db.commit()
    try:
        assert client.get("/api/projects", headers=hb).status_code == 401
    finally:
        with SessionLocal() as db:
            db.scalar(select(TenantMember).where(TenantMember.user_id == uid,
                                                 TenantMember.tenant_id == second["id"])).active = True
            db.commit()


def test_users_list_only_members_of_active_tenant(client, auth, second):
    emails_a = {u["email"] for u in client.get("/api/auth/users", headers=auth).json()}
    emails_b = {u["email"] for u in client.get("/api/auth/users", headers=second["h"]).json()}
    assert "wlasciciel-b@example.com" not in emails_a
    assert emails_b == {"wlasciciel-b@example.com", ADMIN[0]}
    # admin firmy B nie zresetuje hasła kontu, które należy też do firmy A
    with SessionLocal() as db:
        from app.models import User
        uid = db.scalar(select(User.id).where(User.email == ADMIN[0]))
    r = client.put(f"/api/auth/users/{uid}", headers=second["h"],
                   json={"email": ADMIN[0], "name": "x", "role": "estimator", "password": "Inne-Haslo-2026"})
    assert r.status_code == 409
