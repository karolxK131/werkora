"""Historia składu zestawów (etap 5b, E5-04).

Każda zmiana zestawu zostawia poprzedni skład do wglądu; zapisana wersja jest niezmienna (aplikacja i baza).
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select, text

from app.db import SessionLocal
from app.immutability import LockedError
from app.models import AssemblyVersion, Material
from app.tenancy import use_tenant
from tests.conftest import TENANT, make_user


def _body(code, mat_id, qty, equip_cost="10"):
    return {"code": code, "name": f"Zestaw {code}", "unit": "szt",
            "materials": [{"material_id": mat_id, "quantity": qty}],
            "equipment": [{"name": "Podnośnik", "quantity": "1", "unit_cost": equip_cost}]}


@pytest.fixture()
def asm(client, auth):
    with SessionLocal() as db, use_tenant(db, TENANT["id"]):
        mat = db.scalars(select(Material.id).order_by(Material.id)).first()
    code = "HIST-" + uuid.uuid4().hex[:6]
    r = client.post("/api/assemblies", headers=auth, json=_body(code, mat, "2"))
    assert r.status_code == 200, r.text
    return {"id": r.json()["id"], "code": code, "mat": mat}


def test_every_update_keeps_previous_composition(client, auth, asm):
    aid = asm["id"]
    for qty, cost in (("3", "20"), ("5", "30")):
        r = client.put(f"/api/assemblies/{aid}", headers=auth, json=_body(asm["code"], asm["mat"], qty, cost))
        assert r.status_code == 200, r.text
    assert r.json()["version"] == 3

    hist = client.get(f"/api/assemblies/{aid}/versions", headers=auth).json()
    assert [h["version"] for h in hist] == [3, 2, 1]
    assert [h["current"] for h in hist] == [True, False, False]

    expected = {1: ("2", "10"), 2: ("3", "20"), 3: ("5", "30")}
    for ver, (qty, cost) in expected.items():
        d = client.get(f"/api/assemblies/{aid}/versions/{ver}", headers=auth).json()
        assert d["version"] == ver and d["data"]["version"] == ver
        assert float(d["data"]["materials"][0]["quantity"]) == float(qty)
        assert float(d["data"]["equipment"][0]["unit_cost"]) == float(cost)
    assert client.get(f"/api/assemblies/{aid}/versions/99", headers=auth).status_code == 404


def test_saved_version_is_immutable_in_database(asm):
    """Wyzwalacz w bazie zatrzymuje zmianę i usunięcie z pominięciem aplikacji (surowy SQL)."""
    from sqlalchemy.exc import DBAPIError
    for sql in ("UPDATE assembly_versions SET data = '{}' WHERE assembly_id = :a",
                "DELETE FROM assembly_versions WHERE assembly_id = :a"):
        with SessionLocal() as s, use_tenant(s, TENANT["id"]):
            with pytest.raises(DBAPIError, match="wyceny:"):
                s.execute(text(sql), {"a": asm["id"]})
            s.rollback()


def test_history_requires_cost_permission_and_own_firm(client, auth, asm):
    aid = asm["id"]
    emp = make_user(client, auth, "pracownik-historia@example.com", "viewer")
    assert client.get(f"/api/assemblies/{aid}/versions", headers=emp).status_code == 403
    assert client.get(f"/api/assemblies/{aid}/versions/1", headers=emp).status_code == 403

    from app.auth import hash_password
    from app.models import User
    from app.tenants import create_tenant

    with SessionLocal() as s:
        u = User(email=f"wl-hist-{uuid.uuid4().hex[:6]}@example.com", name="Inna firma", role="admin",
                 password_hash=hash_password("Haslo-Innej-Firmy-1"))
        s.add(u)
        s.flush()
        create_tenant(s, "Firma historii", u)
        s.commit()
        email = u.email
    t = client.post("/api/auth/login", data={"username": email, "password": "Haslo-Innej-Firmy-1"}).json()
    other = {"Authorization": f"Bearer {t['access_token']}"}
    assert client.get(f"/api/assemblies/{aid}/versions", headers=other).status_code == 404
    assert client.get(f"/api/assemblies/{aid}/versions/1", headers=other).status_code == 404


def test_saved_version_cannot_be_changed(client, auth, asm):
    with SessionLocal() as s, use_tenant(s, TENANT["id"]):
        v = s.scalar(select(AssemblyVersion).where(AssemblyVersion.assembly_id == asm["id"]))
        v.data = {"podmieniony": True}
        with pytest.raises(LockedError):
            s.flush()
        s.rollback()
    with SessionLocal() as s, use_tenant(s, TENANT["id"]):
        v = s.scalar(select(AssemblyVersion).where(AssemblyVersion.assembly_id == asm["id"]))
        s.delete(v)
        with pytest.raises(LockedError):
            s.flush()
        s.rollback()
