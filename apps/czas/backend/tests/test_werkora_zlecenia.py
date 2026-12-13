"""Werkora – wspólna baza, faza 3: projekt Czasu pracy powiązany ze zleceniem z Wycen (public.projects)."""

import pytest
from sqlalchemy import text

from app.core.db import SessionLocal
from app.projects import estimates
from tests.test_werkora_firmy import FIRM_A, FIRM_B, as_, firms, headers  # noqa: F401 – fixture


def shared() -> bool:
    with SessionLocal() as db:
        return estimates.enabled(db)


def test_jobs_disabled_outside_shared_db(client, firms):  # noqa: F811
    if shared():
        pytest.skip("wspólna baza – sprawdzane niżej")
    r = as_(client, "szef-a").get("/api/v1/projects/estimate-jobs")
    assert r.status_code == 200 and r.json() == {"enabled": False, "items": []}


@pytest.fixture
def jobs():
    """Zlecenia i klienci Wycen dwóch firm (tabele public z CI – kolumny używane przez Czas pracy)."""
    if not shared():
        pytest.skip("tylko we wspólnej bazie Werkora (DATABASE_SCHEMA + tabele Wycen w public)")
    with SessionLocal() as db:
        db.execute(text("DELETE FROM public.projects; DELETE FROM public.clients"))
        db.execute(text("INSERT INTO public.clients (id, tenant_id, name) VALUES "
                        "(901, :a, 'Inwestor A'), (902, :b, 'Inwestor B')"), {"a": FIRM_A, "b": FIRM_B})
        db.execute(text(
            "INSERT INTO public.projects (id, tenant_id, number, name, variant_name, status, investment_address, "
            "client_id, deleted_at, updated_at) VALUES "
            "(801, :a, 'W/1/2026', 'Dom Kowalskich', '', 'accepted', 'Kraków, Długa 1', 901, NULL, now()), "
            "(802, :a, 'W/2/2026', 'Usunięte', '', 'new', '', NULL, now(), now()), "
            "(803, :b, 'B/1/2026', 'Hala B', 'premium', 'in_execution', 'Gdańsk', 902, NULL, now())"),
            {"a": FIRM_A, "b": FIRM_B})
        db.commit()
    yield
    with SessionLocal() as db:
        db.execute(text("DELETE FROM public.projects; DELETE FROM public.clients"))
        db.commit()


def test_firm_sees_only_own_jobs(client, firms, jobs):  # noqa: F811
    r = as_(client, "szef-a").get("/api/v1/projects/estimate-jobs")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["enabled"] is True
    assert [(j["id"], j["client_name"]) for j in body["items"]] == [(801, "Inwestor A")]
    b = as_(client, "szef-b").get("/api/v1/projects/estimate-jobs?q=hala").json()["items"]
    assert [(j["id"], j["name"]) for j in b] == [(803, "Hala B – premium")]
    assert as_(client, "monter-a").get("/api/v1/projects/estimate-jobs").status_code == 403


def test_project_linked_to_job(client, firms, jobs):  # noqa: F811
    as_(client, "szef-a")
    r = client.post("/api/v1/projects", json={"name": "Dom Kowalskich – instalacja", "estimate_project_id": 801},
                    headers=headers())
    assert r.status_code == 201, r.text
    p = r.json()
    assert (p["client_name"], p["location"], p["number"]) == ("Inwestor A", "Kraków, Długa 1", "W/1/2026")
    assert p["estimate"]["name"] == "Dom Kowalskich" and p["estimate_project_id"] == 801
    listed = {x["id"]: x for x in client.get("/api/v1/projects").json()}
    assert listed[p["id"]]["estimate"]["client_name"] == "Inwestor A"
    # drugie powiązanie tego samego zlecenia, zlecenie usunięte i zlecenie innej firmy – odrzucone
    dup = client.post("/api/v1/projects", json={"name": "Drugi", "estimate_project_id": 801}, headers=headers())
    assert dup.status_code == 409
    for foreign in (802, 803):
        r = client.post("/api/v1/projects", json={"name": "Obce", "estimate_project_id": foreign}, headers=headers())
        assert r.status_code == 422, (foreign, r.text)
    # odpięcie zlecenia
    body = {k: p[k] for k in ("number", "name", "client_name", "location", "status")} | {"estimate_project_id": None}
    r = client.put(f"/api/v1/projects/{p['id']}", json=body, headers=headers())
    assert r.status_code == 200 and r.json()["estimate"] is None
