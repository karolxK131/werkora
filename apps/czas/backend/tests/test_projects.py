"""Projekty i czas projektowy: członkowie, podział dnia karty, kontrole (T-11), pełny podział przy wysyłce."""

from datetime import date

import pytest

from app.core.db import SessionLocal
from app.identity.models import User
from tests.conftest import role_headers

START = date(2026, 1, 5)
WEEK = "2026-11-23"
DAYS = [f"2026-11-{d}" for d in range(23, 30)]


def _uid(email):
    with SessionLocal() as db:
        return db.query(User).filter_by(email=email).one().id


def _link(email, employee_id):
    with SessionLocal() as db:
        db.query(User).filter_by(email=email).one().employee_id = employee_id
        db.commit()


@pytest.fixture
def s(client, owner):
    t = {"valid_from": str(START), "contract_type": "UOP", "manager_user_id": _uid("manager@firma.pl")}
    emp = client.post("/api/v1/employees", headers=owner, json={
        "first_name": "Jan", "last_name": "Testowy", "cooperation_start": str(START), "terms": t}).json()["id"]
    _link("employee@firma.pl", emp)
    m = role_headers(client, "MANAGER")
    p = client.post("/api/v1/projects", headers=m, json={"number": "P-1", "name": "Hala A", "budget_minutes": 600})
    assert p.status_code == 201, p.text
    return {"emp": emp, "e": role_headers(client, "EMPLOYEE"), "m": m, "o": owner, "p": p.json()["id"]}


def _day(d, allocations=(), start="07:00", end="15:00"):
    return {"work_date": d, "day_type": "work", "start_time": start, "end_time": end, "break_minutes": 0,
            "allocations": list(allocations)}


def _save(client, h, days, version=0):
    return client.put(f"/api/v1/me/timesheets/{WEEK}", headers=h, json={"version": version, "days": days})


def test_manager_creates_own_project_and_adds_member(client, s):
    p = client.get(f"/api/v1/projects/{s['p']}", headers=s["m"]).json()
    assert p["manager_user_id"] == _uid("manager@firma.pl") and p["can_manage"]
    r = client.post(f"/api/v1/projects/{s['p']}/members", headers=s["m"], json={"employee_id": s["emp"]})
    assert r.status_code == 201 and [x["name"] for x in r.json()["members"]] == ["Jan Testowy"]
    assert client.post(f"/api/v1/projects/{s['p']}/members", headers=s["m"],
                       json={"employee_id": s["emp"]}).status_code == 409
    # pracownik widzi projekt, w którym jest; nie może go zmieniać
    assert [x["id"] for x in client.get("/api/v1/me/projects", headers=s["e"]).json()] == [s["p"]]
    assert client.put(f"/api/v1/projects/{s['p']}", headers=s["e"], json={"name": "X"}).status_code == 403


def test_employee_sees_only_own_projects(client, s):
    assert client.get("/api/v1/projects", headers=s["e"]).json() == []
    assert client.get(f"/api/v1/projects/{s['p']}", headers=s["e"]).status_code == 404
    assert len(client.get("/api/v1/projects", headers=role_headers(client, "ACCOUNTANT")).json()) == 1


def test_manager_cannot_edit_others_project(client, s):
    p = client.post("/api/v1/projects", headers=s["o"], json={"name": "Szefa"}).json()["id"]
    assert client.get(f"/api/v1/projects/{p}", headers=s["m"]).status_code == 404
    assert client.post("/api/v1/projects", headers=s["m"],
                       json={"name": "Cudzy", "manager_user_id": _uid("admin@firma.pl")}).status_code == 403


def test_t11_allocations_limited_by_worked_time(client, s):
    client.post(f"/api/v1/projects/{s['p']}/members", headers=s["m"], json={"employee_id": s["emp"]})
    ok = [{"project_id": s["p"], "minutes": 300}, {"category": "internal", "minutes": 120},
          {"category": "other", "minutes": 60}]
    r = _save(client, s["e"], [_day(DAYS[0], ok)])
    assert r.status_code == 200, r.text
    assert [a["minutes"] for a in r.json()["days"][0]["allocations"]] == [300, 120, 60]
    assert r.json()["days"][0]["allocations"][0]["project_name"] == "Hala A"
    too_much = [{"project_id": s["p"], "minutes": 300}, {"category": "internal", "minutes": 240}]
    r = _save(client, s["e"], [_day(DAYS[0], too_much)], version=1)
    assert r.status_code == 422 and "przekracza" in r.json()["detail"]
    r = _save(client, s["e"], [_day(DAYS[0], [{"project_id": s["p"], "minutes": 60}] * 2)], version=1)
    assert r.status_code == 422


def test_only_member_projects(client, s):
    r = _save(client, s["e"], [_day(DAYS[0], [{"project_id": s["p"], "minutes": 60}])])
    assert r.status_code == 422 and "członkiem" in r.json()["detail"]
    client.post(f"/api/v1/projects/{s['p']}/members", headers=s["m"], json={"employee_id": s["emp"]})
    p = client.get(f"/api/v1/projects/{s['p']}", headers=s["m"]).json()
    client.put(f"/api/v1/projects/{s['p']}", headers=s["m"], json={**{k: p[k] for k in (
        "number", "name", "client_name", "location", "start_date", "end_date", "budget_minutes", "notes")},
        "status": "completed"})
    assert _save(client, s["e"], [_day(DAYS[0], [{"project_id": s["p"], "minutes": 60}])]).status_code == 422


def test_full_allocation_required_at_submit(client, s):
    client.post(f"/api/v1/projects/{s['p']}/members", headers=s["m"], json={"employee_id": s["emp"]})
    days = [_day(d, [{"project_id": s["p"], "minutes": 480}]) for d in DAYS[:4]] + [
        _day(DAYS[4], [{"project_id": s["p"], "minutes": 240}])]
    v = _save(client, s["e"], days).json()["version"]
    r = client.post(f"/api/v1/me/timesheets/{WEEK}/submit", headers=s["e"], json={"version": v})
    assert r.status_code == 422 and "27.11" in r.json()["detail"]
    # firma może wyłączyć wymóg (D-07)
    client.patch("/api/v1/org/settings", headers=s["o"], json={"require_full_allocation": False})
    assert client.post(f"/api/v1/me/timesheets/{WEEK}/submit", headers=s["e"],
                       json={"version": v}).status_code == 200


def test_no_requirement_without_projects(client, s):
    v = _save(client, s["e"], [_day(d) for d in DAYS[:5]]).json()["version"]
    assert client.post(f"/api/v1/me/timesheets/{WEEK}/submit", headers=s["e"],
                       json={"version": v}).status_code == 200


def test_project_hours_and_budget(client, s):
    client.post(f"/api/v1/projects/{s['p']}/members", headers=s["m"], json={"employee_id": s["emp"]})
    days = [_day(d, [{"project_id": s["p"], "minutes": 480}]) for d in DAYS[:5]]
    v = _save(client, s["e"], days).json()["version"]
    t = client.post(f"/api/v1/me/timesheets/{WEEK}/submit", headers=s["e"], json={"version": v}).json()
    p = client.get(f"/api/v1/projects/{s['p']}", headers=s["m"]).json()
    assert (p["total_minutes"], p["approved_minutes"], p["budget_percent"]) == (2400, 0, 400)
    client.post(f"/api/v1/timesheets/{t['id']}/approve", headers=s["m"], json={"version": t["version"]})
    p = client.get(f"/api/v1/projects/{s['p']}", headers=s["m"]).json()
    assert p["approved_minutes"] == 2400 and p["members"][0]["minutes"] == 2400


def test_previous_week_copies_allocations(client, s):
    client.post(f"/api/v1/projects/{s['p']}/members", headers=s["m"], json={"employee_id": s["emp"]})
    _save(client, s["e"], [_day(DAYS[0], [{"project_id": s["p"], "minutes": 480}])])
    r = client.post("/api/v1/me/timesheets/2026-11-30/prefill", headers=s["e"], json={"source": "previous_week"})
    assert r.json()[0]["allocations"][0]["project_id"] == s["p"]


def test_correction_keeps_allocations_in_snapshot(client, s):
    from app.worktime.models import TimesheetRevision

    client.post(f"/api/v1/projects/{s['p']}/members", headers=s["m"], json={"employee_id": s["emp"]})
    days = [_day(d, [{"project_id": s["p"], "minutes": 480}]) for d in DAYS[:5]]
    v = _save(client, s["e"], days).json()["version"]
    t = client.post(f"/api/v1/me/timesheets/{WEEK}/submit", headers=s["e"], json={"version": v}).json()
    t = client.post(f"/api/v1/timesheets/{t['id']}/approve", headers=s["m"], json={"version": t["version"]}).json()
    days[0]["allocations"] = [{"category": "internal", "minutes": 480}]
    r = client.put(f"/api/v1/timesheets/{t['id']}", headers=s["m"],
                   json={"version": t["version"], "days": days, "reason": "Magazyn, nie hala"})
    assert r.status_code == 200 and r.json()["days"][0]["allocations"][0]["category"] == "internal"
    with SessionLocal() as db:
        rev = db.query(TimesheetRevision).filter_by(action="correct").one()
        assert rev.snapshot["days"][0]["allocations"][0]["project_id"] == s["p"]
