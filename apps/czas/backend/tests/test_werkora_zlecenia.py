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


# --- faza 4: godziny zleceń dla Wycen (widoki werkora_job_hours / werkora_job_labor_cost) ---

def _views():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0014_werkora_godziny_zlecen.py"
    spec = importlib.util.spec_from_file_location("m0014", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_job_hours_view_for_estimates(client, owner):
    from app.org.models import Company
    from app.projects.models import Project
    from tests.conftest import role_headers
    from tests.test_projects import DAYS, WEEK, _day, _link, _save, _uid

    t = {"valid_from": "2026-01-05", "contract_type": "UOP", "manager_user_id": _uid("manager@firma.pl")}
    emp = client.post("/api/v1/employees", headers=owner, json={
        "first_name": "Jan", "last_name": "Monter", "cooperation_start": "2026-01-05", "terms": t}).json()["id"]
    _link("employee@firma.pl", emp)
    m, e = role_headers(client, "MANAGER"), role_headers(client, "EMPLOYEE")
    pid = client.post("/api/v1/projects", headers=m, json={"name": "Dom Kowalskich"}).json()["id"]
    client.post(f"/api/v1/projects/{pid}/members", headers=m, json={"employee_id": emp})
    with SessionLocal() as db:
        p = db.get(Project, pid)
        p.estimate_project_id = 801
        db.get(Company, p.company_id).tenant_id = FIRM_A
        db.commit()
    v = _save(client, e, [_day(d, [{"project_id": pid, "minutes": 480}]) for d in DAYS[:5]]).json()["version"]
    ts = client.post(f"/api/v1/me/timesheets/{WEEK}/submit", headers=e, json={"version": v}).json()
    assert "id" in ts, ts
    mod = _views()
    with SessionLocal() as db:
        db.execute(text(mod.HOURS))
        db.execute(text(mod.COST))
        q = text("SELECT employee_name, approved_minutes, total_minutes FROM werkora_job_hours "
                 "WHERE estimate_project_id = 801")
        assert db.execute(q).all() == []  # bez app.tenant_id nic
        db.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": FIRM_B})
        assert db.execute(q).all() == []  # inna firma Werkory nic
        db.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": FIRM_A})
        assert [tuple(r) for r in db.execute(q)] == [("Jan Monter", 0, 2400)]
        db.commit()
    client.post(f"/api/v1/timesheets/{ts['id']}/approve", headers=m, json={"version": ts["version"]})
    with SessionLocal() as db:
        db.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": FIRM_A})
        assert [tuple(r) for r in db.execute(q)] == [("Jan Monter", 2400, 2400)]
        assert db.execute(text("SELECT count(*) FROM werkora_job_labor_cost")).scalar() == 0  # brak zamrożonych
        db.execute(text("DROP VIEW werkora_job_labor_cost; DROP VIEW werkora_job_hours"))
        db.commit()
