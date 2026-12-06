"""Eksport i usunięcie firmy, usunięcie konta (etap 7a, E7-04c/d, J-4)."""
from __future__ import annotations

import io
import zipfile

import pytest
from sqlalchemy import select, text

from app.db import Base, SessionLocal
from app.models import Project, Tenant, TenantMember, User
from app.tenancy import all_tenants, use_tenant
from tests.conftest import RLS_MODE, TENANT, make_user

PW = "Haslo-Usuwanej-Firmy-1"


def login(client, email, pw):
    r = client.post("/api/auth/login", data={"username": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def firm(client, auth):
    from app.auth import hash_password
    from app.tenants import add_member, create_tenant

    with SessionLocal() as db:
        o = User(email="wlasciciel-usun@example.com", name="Właściciel U", role="admin", password_hash=hash_password(PW))
        db.add(o)
        db.flush()
        t = create_tenant(db, "Firma do usunięcia", o)
        tid = t.id
        db.commit()
    h = login(client, "wlasciciel-usun@example.com", PW)
    # osoba należąca też do firmy testowej nr 1 – jej konto musi przetrwać usunięcie firmy U
    make_user(client, auth, "wspolny-usun@example.com", "estimator")
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "wspolny-usun@example.com"))
        add_member(db, tid, u, "estimator")
        db.commit()
    p = client.post("/api/projects", headers=h, json={"name": "Projekt firmy U", "start": "sections",
                                                      "new_client": {"name": "Klient firmy U"}}).json()
    sec = client.get(f"/api/projects/{p['id']}", headers=h).json()["sections"][0]
    client.post(f"/api/projects/{p['id']}/items", headers=h, json={"section_id": sec["id"], "source_type": "manual",
                                                                   "name": "Gniazdo", "quantity": "2", "unit_cost": "10"})
    r = client.post(f"/api/projects/{p['id']}/offers", headers=h,
                    json={"kind": "detailed", "accept_missing_prices": True, "mark_sent": True})
    assert r.status_code == 200, r.text

    return {"id": tid, "h": h, "pdf": r.content}


def _rows_of(tid) -> dict[str, int]:
    out = {}
    with SessionLocal() as db, all_tenants(db):
        for table in Base.metadata.sorted_tables:
            if "tenant_id" in table.c:
                if RLS_MODE:
                    continue  # rola aplikacji widzi tylko bieżącą firmę – sprawdzamy niżej rolą właściciela
                n = db.execute(select(table.c.tenant_id).where(table.c.tenant_id == tid)).all()
                if n:
                    out[table.name] = len(n)
    return out


def _owner_rows_of(tid) -> dict[str, int]:
    from app.purge import owner_engine, set_conn_tenant

    eng, out = owner_engine(), {}
    with eng.begin() as conn:
        set_conn_tenant(conn, tid)
        for table in Base.metadata.sorted_tables:
            if "tenant_id" in table.c:
                n = len(conn.execute(select(table.c.tenant_id).where(table.c.tenant_id == tid)).all())
                if n:
                    out[table.name] = n
    eng.dispose()
    return out


def test_tenant_export_contains_data_and_files(client, firm):
    r = client.get("/api/tenant/export", headers=firm["h"])
    assert r.status_code == 200, r.text
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = z.namelist()
    assert "dane-firmy.json" in names
    pdfs = [n for n in names if n.startswith("dokumenty/offer_pdf/")]
    assert pdfs and z.read(pdfs[0]) == firm["pdf"]
    assert b"totp_secret" not in z.read("dane-firmy.json") and b"password_hash" not in z.read("dane-firmy.json")


def test_request_cancel_and_purge(client, auth, firm, tmp_path):
    from app.storage import get_storage

    h = firm["h"]
    assert client.post("/api/tenant/deletion", headers=h, json={"confirm_name": "zła", "password": PW}).status_code == 400
    assert client.post("/api/tenant/deletion", headers=h,
                       json={"confirm_name": "Firma do usunięcia", "password": "zle-haslo-1234"}).status_code == 400
    r = client.post("/api/tenant/deletion", headers=h, json={"confirm_name": "Firma do usunięcia", "password": PW})
    assert r.status_code == 200
    assert client.get("/api/projects", headers=h).status_code == 401  # sesje w firmie zakończone
    h = login(client, "wlasciciel-usun@example.com", PW)
    assert client.get("/api/projects", headers=h).status_code == 403  # bez aktywnej firmy
    pend = client.get("/api/tenant/deletions", headers=h).json()
    assert len(pend) == 1 and pend[0]["name"] == "Firma do usunięcia"
    # cofnięcie wniosku przywraca dostęp
    assert client.post("/api/tenant/deletion/cancel", headers=h, json={"tenant_id": pend[0]["tenant_id"]}).json()["ok"]
    h = login(client, "wlasciciel-usun@example.com", PW)
    assert client.get("/api/projects", headers=h).status_code == 200

    with SessionLocal() as db, use_tenant(db, TENANT["id"]):
        other_projects = db.scalars(select(Project.id)).all()
    before = _owner_rows_of(firm["id"])
    assert {"projects", "offers", "documents", "project_versions"} <= set(before)
    keys = get_storage().keys(f"{firm['id']}/")
    assert keys

    from app.tenants import main
    assert main(["purge", "--tenant", str(firm["id"]), "--confirm", "zła nazwa"]) == 2
    assert main(["purge", "--tenant", str(firm["id"]), "--confirm", "Firma do usunięcia"]) == 0

    assert _owner_rows_of(firm["id"]) == {}
    assert get_storage().keys(f"{firm['id']}/") == []
    with SessionLocal() as db:
        assert db.get(Tenant, firm["id"]) is None
        owner = db.scalar(select(User).where(User.email.like("usuniety-%"), User.name.like("Usunięty%")))
        assert owner is not None and not owner.active and owner.totp_secret is None
        shared = db.scalar(select(User).where(User.email == "wspolny-usun@example.com"))
        assert shared.active and shared.deleted_at is None
        assert db.scalar(select(TenantMember).where(TenantMember.user_id == shared.id))  # w firmie nr 1 zostaje
    with SessionLocal() as db, use_tenant(db, TENANT["id"]):
        assert db.scalars(select(Project.id)).all() == other_projects  # inne firmy nietknięte
    assert client.post("/api/auth/login", data={"username": "wlasciciel-usun@example.com",
                                                "password": PW}).status_code == 401


@pytest.mark.skipif(not RLS_MODE, reason="rola aplikacji bez praw właściciela – tylko w trybie RLS (PostgreSQL)")
def test_app_role_cannot_use_purge_flag(client, auth):
    """Rola aplikacji ustawiająca wyceny.purge nadal nie usunie dokumentu (furtka tylko dla właściciela tabel)."""
    from app.db import engine
    from tests.test_gdpr import _project_with_client

    _project_with_client(client, auth)  # firma nr 1 ma co najmniej jeden dokument
    with engine.connect() as conn:
        conn.execute(text("SET LOCAL wyceny.purge = 'on'"))
        conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(TENANT["id"])})
        assert conn.execute(text("SELECT count(*) FROM documents")).scalar() > 0
        with pytest.raises(Exception, match="wyceny:"):
            conn.execute(text("DELETE FROM documents"))
        conn.rollback()


def test_delete_own_account(client, auth):
    h = make_user(client, auth, "odchodzacy@example.com", "estimator")
    assert client.post("/api/auth/account/delete", headers=h, json={"password": "zle-haslo-1234"}).status_code == 400
    r = client.post("/api/auth/account/delete", headers=h, json={"password": "Moje-Haslo-2026"})
    assert r.status_code == 200
    assert client.get("/api/projects", headers=h).status_code == 401
    with SessionLocal() as db:
        assert db.scalar(select(User).where(User.email == "odchodzacy@example.com")) is None
    assert client.post("/api/auth/login", data={"username": "odchodzacy@example.com",
                                                "password": "Moje-Haslo-2026"}).status_code == 401
    # właściciel firmy nie usunie konta bez przekazania firmy
    assert client.post("/api/auth/account/delete", headers=auth,
                       json={"password": "Test-Admin-2026"}).status_code == 409
