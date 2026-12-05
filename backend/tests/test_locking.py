"""Zatwierdzanie wersji i blokada projektu po wysłaniu oferty (etap 5b, E5-03, decyzja H-3).

Projekt w statusie po wysłaniu oferty nie zmienia treści żadną trasą; wraca do wyceny tylko przez
„Wróć do wyceny” z powodem w historii. Zatwierdzona wersja i dokument są niezmienne w aplikacji i w bazie.
"""

from __future__ import annotations

import pytest
from sqlalchemy import select, text

from app.db import SessionLocal
from tests.conftest import TENANT


@pytest.fixture()
def sent(client, auth):
    """Kopia projektu demo z wysłaną ofertą (status „wysłana”)."""
    from app.models import Project
    from app.tenancy import use_tenant

    with SessionLocal() as db, use_tenant(db, TENANT["id"]):
        src = db.scalars(select(Project.id).where(Project.deleted_at.is_(None)).order_by(Project.id)).first()
    p = client.post(f"/api/projects/{src}/duplicate", headers=auth, json={"name": "Blokada – test"}).json()
    r = client.post(f"/api/projects/{p['id']}/offers", headers=auth,
                    json={"kind": "detailed", "accept_missing_prices": True, "mark_sent": True})
    assert r.status_code == 200, r.text
    full = client.get(f"/api/projects/{p['id']}", headers=auth).json()
    assert full["status"] == "sent" and full["locked"] is True
    return {"project": full, "offer_id": int(r.headers["X-Offer-Id"]), "pdf": r.content}


def _content(client, auth, pid):
    p = client.get(f"/api/projects/{pid}", headers=auth).json()
    return p["sections"], p["calculation"]["net"], p["name"]


def test_offer_approves_its_version(client, auth, sent):
    v = sent["project"]["versions"][0]
    assert v["status"] == "approved" and v["approved_at"]
    detail = client.get(f"/api/versions/{v['id']}", headers=auth).json()
    assert detail["status"] == "approved" and detail["totals"]["net"] == detail["calculation"]["net"]
    assert detail["recalculation_differs"] == {}


def test_every_content_change_is_refused_while_sent(client, auth, sent):
    p = sent["project"]
    pid, sec = p["id"], p["sections"][0]
    item = sec["items"][0]
    comp = item["components"][0]
    before = _content(client, auth, pid)
    calls = [
        ("PATCH", f"/api/projects/{pid}", {"name": "zmiana"}),
        ("POST", f"/api/projects/{pid}/sections", {"name": "Nowa sekcja"}),
        ("PUT", f"/api/sections/{sec['id']}", {"name": "Inna nazwa"}),
        ("DELETE", f"/api/sections/{sec['id']}", None),
        ("POST", f"/api/projects/{pid}/sections/reorder", {"ids": [s["id"] for s in reversed(p["sections"])]}),
        ("POST", f"/api/projects/{pid}/items", {"section_id": sec["id"], "source_type": "manual", "name": "x",
                                                "quantity": "1", "unit_cost": "10"}),
        ("PATCH", f"/api/items/{item['id']}", {"quantity": "999"}),
        ("DELETE", f"/api/items/{item['id']}", None),
        ("POST", f"/api/items/{item['id']}/components", {"kind": "other", "name": "dodatek"}),
        ("PATCH", f"/api/components/{comp['id']}", {"qty_per_unit": "5"}),
        ("DELETE", f"/api/components/{comp['id']}", None),
        ("POST", f"/api/projects/{pid}/refresh-prices", {}),
        ("POST", f"/api/versions/{p['versions'][0]['id']}/restore", None),
    ]
    for method, url, body in calls:
        r = client.request(method, url, headers=auth, json=body)
        assert r.status_code == 409, f"{method} {url}: {r.status_code} {r.text[:200]}"
        assert r.json().get("locked") is True
    assert _content(client, auth, pid) == before
    # kopiowanie pozycji DO zablokowanego projektu też jest zmianą jego treści
    from app.models import Project
    from app.tenancy import use_tenant

    with SessionLocal() as db, use_tenant(db, TENANT["id"]):
        other = db.scalars(select(Project).where(Project.id != pid, Project.deleted_at.is_(None),
                                                 Project.status.not_in(["sent", "awaiting", "accepted"]))).first()
        other_item = other.sections[0].items[0].id
        other_id = other.id
    r = client.post(f"/api/projects/{other_id}/copy-items", headers=auth,
                    json={"item_ids": [other_item], "target_project_id": pid})
    assert r.status_code == 409
    assert _content(client, auth, pid) == before
    # dozwolone: zmiana statusu w obrębie „po wysłaniu”, nowa oferta (nowa wersja), kopia projektu
    assert client.post(f"/api/projects/{pid}/status", headers=auth, json={"status": "accepted"}).status_code == 200
    assert client.post(f"/api/projects/{pid}/versions", headers=auth, json={"label": "migawka"}).status_code == 200
    assert client.post(f"/api/projects/{pid}/duplicate", headers=auth, json={}).status_code == 200


def test_only_reopen_with_reason_unlocks_and_keeps_offer(client, auth, sent):
    pid = sent["project"]["id"]
    r = client.post(f"/api/projects/{pid}/status", headers=auth, json={"status": "in_progress"})
    assert r.status_code == 409 and "Wróć do wyceny" in r.json()["detail"]
    assert client.post(f"/api/projects/{pid}/reopen", headers=auth, json={"reason": ""}).status_code == 422
    r = client.post(f"/api/projects/{pid}/reopen", headers=auth, json={"reason": "Klient zmienił zakres"})
    assert r.status_code == 200 and r.json()["status"] == "in_progress" and r.json()["locked"] is False
    h = client.get(f"/api/projects/{pid}/history", headers=auth).json()
    reopen = next(x for x in h if x["action"] == "reopen")
    assert reopen["detail"]["reason"] == "Klient zmienił zakres" and reopen["detail"]["old"] == "sent"
    item = sent["project"]["sections"][0]["items"][0]
    assert client.patch(f"/api/items/{item['id']}", headers=auth, json={"quantity": "999"}).status_code == 200
    # wysłana oferta i zatwierdzona wersja bez zmian
    assert client.get(f"/api/offers/{sent['offer_id']}/pdf", headers=auth).content == sent["pdf"]
    v = sent["project"]["versions"][0]
    after = client.get(f"/api/versions/{v['id']}", headers=auth).json()
    assert after["status"] == "approved" and after["totals"]["net"] == v["net"]
    assert client.post(f"/api/projects/{pid}/reopen", headers=auth, json={"reason": "jeszcze raz"}).status_code == 409


def test_manual_approval_and_orm_guard(client, auth, sent):
    from app.immutability import LockedError
    from app.models import ProjectVersion
    from app.tenancy import use_tenant

    pid = sent["project"]["id"]
    client.post(f"/api/projects/{pid}/reopen", headers=auth, json={"reason": "poprawki"})
    p = client.post(f"/api/projects/{pid}/versions", headers=auth, json={"label": "robocza"}).json()
    draft = next(v for v in p["versions"] if v["label"] == "robocza")
    assert draft["status"] == "draft"
    r = client.post(f"/api/versions/{draft['id']}/approve", headers=auth)
    assert r.status_code == 200
    assert next(v for v in r.json()["versions"] if v["id"] == draft["id"])["status"] == "approved"
    assert client.post(f"/api/versions/{draft['id']}/approve", headers=auth).status_code == 409
    with SessionLocal() as db, use_tenant(db, TENANT["id"]):
        v = db.get(ProjectVersion, draft["id"])
        v.label = "podmiana"
        with pytest.raises(LockedError):
            db.flush()
        db.rollback()
        v = db.get(ProjectVersion, draft["id"])
        db.delete(v)
        with pytest.raises(LockedError):
            db.flush()
        db.rollback()


def test_database_refuses_changes_to_approved_versions_and_documents(client, auth, sent):
    """Druga warstwa: zapytanie SQL z pominięciem aplikacji też nie przejdzie (wyzwalacze)."""
    from sqlalchemy.exc import DBAPIError

    from app.models import Offer
    from app.tenancy import use_tenant

    vid = sent["project"]["versions"][0]["id"]
    with SessionLocal() as db, use_tenant(db, TENANT["id"]):
        doc_id = db.get(Offer, sent["offer_id"]).document_id
    for sql, params in (
        ("UPDATE project_versions SET label = 'podmiana' WHERE id = :id", {"id": vid}),
        ("UPDATE project_versions SET totals = data WHERE id = :id", {"id": vid}),
        ("DELETE FROM project_versions WHERE id = :id", {"id": vid}),
        ("UPDATE documents SET sha256 = 'x' WHERE id = :id", {"id": doc_id}),
        ("DELETE FROM documents WHERE id = :id", {"id": doc_id}),
    ):
        with SessionLocal() as db, use_tenant(db, TENANT["id"]):
            with pytest.raises(DBAPIError, match="wyceny:"):
                db.execute(text(sql), params)
            db.rollback()
    # wersja robocza (niezatwierdzona) – zwykła zmiana dozwolona
    p = client.post(f"/api/projects/{sent['project']['id']}/versions", headers=auth, json={"label": "r"}).json()
    draft = next(v for v in p["versions"] if v["status"] == "draft")
    with SessionLocal() as db, use_tenant(db, TENANT["id"]):
        db.execute(text("UPDATE project_versions SET label = 'robocza 2' WHERE id = :id"), {"id": draft["id"]})
        db.commit()
