"""Werkora (faza 5): plany Projektowania na serwerze firmy – zapis z rewizją, konflikt, dostęp do modułu."""

import uuid

import pytest

from tests.test_platform import enable, login



def make_plan(extra: bytes = b"") -> bytes:
    """Minimalny poprawny plik .planer (ZIP z manifestem i projektem)."""
    import io
    import json
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("manifest.json", json.dumps({"format": "planer-instalacji", "formatVersion": 1}))
        z.writestr("project.json", json.dumps({"name": "Dom"}))
        if extra:
            z.writestr("extra.bin", extra)
    return buf.getvalue()


PLAN = make_plan()


def make_firm(client, email, name, projects=True):
    from app.auth import hash_password
    from app.db import SessionLocal
    from app.models import User
    from app.tenants import create_tenant

    with SessionLocal() as db:
        o = User(email=email, name=name, role="admin", password_hash=hash_password("Haslo-Firmy-P-1"))
        db.add(o)
        db.flush()
        tid = create_tenant(db, f"Firma {name}", o).id
        db.commit()
    if projects:
        enable(tid, "PROJECTS")
    return {"id": tid, "owner": login(client, email, "Haslo-Firmy-P-1")}


@pytest.fixture(scope="module")
def projects_firm(client):
    """Firma P z modułem Projektowanie i właścicielem."""
    return make_firm(client, "wlasciciel-p@example.com", "Właściciel P")


def put(client, h, uid, data, base, name="Dom parter"):
    return client.put(f"/api/platform/plans/{uid}", headers={**h, "Content-Type": "application/x-planer"},
                      params={"name": name, "base_revision": base}, content=data)


def test_save_list_get_and_conflict(client, projects_firm):
    h = projects_firm["owner"]
    uid = uuid.uuid4()
    r = put(client, h, uid, PLAN, 0)
    assert r.status_code == 200, r.text
    assert r.json()["revision"] == 1 and r.json()["updated_by"] == "Właściciel P"
    assert [p["uid"] for p in client.get("/api/platform/plans", headers=h).json()] == [str(uid)]
    got = client.get(f"/api/platform/plans/{uid}", headers=h)
    assert got.content == PLAN and got.headers["X-Plan-Revision"] == "1"
    v2 = make_plan(b"v2")
    assert put(client, h, uid, v2, 1).json()["revision"] == 2
    # drugie urządzenie zaczęło od rewizji 1 – konflikt, nic nie nadpisane
    c = put(client, h, uid, make_plan(b"stare"), 1)
    assert c.status_code == 409 and c.json()["revision"] == 2
    assert client.get(f"/api/platform/plans/{uid}", headers=h).content == v2
    # nadpisanie świadome: od rewizji z serwera
    assert put(client, h, uid, make_plan(b"v3"), 2).json()["revision"] == 3
    assert client.delete(f"/api/platform/plans/{uid}", headers=h).status_code == 200
    assert client.get(f"/api/platform/plans/{uid}", headers=h).status_code == 404


def test_rejects_non_plan_and_missing(client, projects_firm):
    h = projects_firm["owner"]
    assert put(client, h, uuid.uuid4(), b"not a zip", 0).status_code == 422
    assert put(client, h, uuid.uuid4(), PLAN, 5).status_code == 404


def test_rejects_zip_that_is_not_a_planer_file(client, projects_firm):
    import io
    import zipfile

    h = projects_firm["owner"]
    assert put(client, h, uuid.uuid4(), b"PK\x03\x04" + b"losowe" * 100, 0).status_code == 422
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("cokolwiek.txt", "x")
    assert put(client, h, uuid.uuid4(), buf.getvalue(), 0).status_code == 422
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("manifest.json", '{"format": "inny"}')
        z.writestr("project.json", "{}")
    assert put(client, h, uuid.uuid4(), buf.getvalue(), 0).status_code == 422


def test_requires_projects_module(client):
    bez = make_firm(client, "wlasciciel-bez-planow@example.com", "Bez planów", projects=False)
    assert client.get("/api/platform/plans", headers=bez["owner"]).status_code == 403


def test_other_firm_does_not_see_plans(client, projects_firm):
    uid = uuid.uuid4()
    assert put(client, projects_firm["owner"], uid, PLAN, 0).status_code == 200
    other = make_firm(client, "wlasciciel-q@example.com", "Właściciel Q")["owner"]
    assert client.get("/api/platform/plans", headers=other).json() == []
    assert client.get(f"/api/platform/plans/{uid}", headers=other).status_code == 404
    assert put(client, other, uid, PLAN, 1).status_code == 404
    assert client.delete(f"/api/platform/plans/{uid}", headers=other).status_code == 404
    assert client.get(f"/api/platform/plans/{uid}", headers=projects_firm["owner"]).content == PLAN


def test_viewer_role_reads_but_cannot_save(client, projects_firm):
    from app.db import SessionLocal
    from app.models import MemberModuleRole, User
    from tests.test_platform import login as plogin

    h = projects_firm["owner"]
    uid = uuid.uuid4()
    assert put(client, h, uid, PLAN, 0).status_code == 200
    from tests.conftest import make_user

    make_user(client, h, "podglad-p@example.com", "none")  # członek firmy bez Wycen
    from app.tenancy import use_tenant

    with SessionLocal() as db, use_tenant(db, projects_firm["id"]):
        u = db.query(User).filter_by(email="podglad-p@example.com").one()
        db.add(MemberModuleRole(tenant_id=projects_firm["id"], user_id=u.id, module="PROJECTS", role="viewer"))
        db.commit()
    v = plogin(client, "podglad-p@example.com")
    assert client.get(f"/api/platform/plans/{uid}", headers=v).content == PLAN
    assert put(client, v, uid, make_plan(b"x"), 1).status_code == 403
    assert client.delete(f"/api/platform/plans/{uid}", headers=v).status_code == 403


from tests.test_werkora_plan import _body, _project  # noqa: E402


def test_plan_import_links_server_plan_to_job(client, projects_firm):
    """R2 4: plan zapisany na serwerze dostaje estimate_project_id zlecenia, do którego trafił „Do Wycen”."""
    import uuid

    auth = projects_firm["owner"]
    uid = str(uuid.uuid4())
    h = {**auth, "Content-Type": "application/x-planer"}
    r = client.put(f"/api/platform/plans/{uid}", headers=h, params={"name": "Plan D-W8", "base_revision": 0},
                   content=make_plan(b"plan-dw8"))
    assert r.status_code == 200, r.text
    assert client.get("/api/platform/plans", headers=auth).json()
    pid = _project(client, auth)
    assert client.post(f"/api/projects/{pid}/plan-import", headers=auth, json=_body(uid)).status_code == 200
    meta = next(x for x in client.get("/api/platform/plans", headers=auth).json() if x["uid"] == uid)
    assert meta["estimate_project_id"] == pid
    # plan_uid nie jest UUID-em – 422; nieistniejący plan na serwerze (tylko lokalny) – bez błędu
    assert client.post(f"/api/projects/{pid}/plan-import", headers=auth,
                       json={**_body(uid), "plan_uid": "nie-uuid"}).status_code == 422
    assert client.get("/api/plan-links", params={"plan_uid": str(uuid.uuid4())}, headers=auth).json() == []
