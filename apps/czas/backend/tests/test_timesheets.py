"""Karty czasu: zapis, wysyłka, zatwierdzanie, zwrot, korekta, zakres kierownika (TIME_TRACKING_DESIGN §3)."""

from datetime import date

import pytest

from app.core.audit import AuditLog
from app.core.db import SessionLocal
from app.identity.models import User
from app.worktime.models import TimesheetRevision
from tests.conftest import login, role_headers

START = date(2026, 1, 5)
WEEK = "2026-11-23"          # pn, tydzień bez świąt
DAYS = [f"2026-11-{d}" for d in range(23, 30)]


def _uid(email):
    with SessionLocal() as db:
        return db.query(User).filter_by(email=email).one().id


def _link(email, employee_id):
    with SessionLocal() as db:
        db.query(User).filter_by(email=email).one().employee_id = employee_id
        db.commit()


def _employee(client, owner, first="Jan", **terms):
    t = {"valid_from": str(START), "contract_type": "UOP", "manager_user_id": _uid("manager@firma.pl"), **terms}
    r = client.post("/api/v1/employees", headers=owner, json={
        "first_name": first, "last_name": "Testowy", "cooperation_start": t["valid_from"], "terms": t})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _day(d, start="07:00", end="15:00", brk=0, kind="work"):
    return {"work_date": d, "day_type": kind, "start_time": start, "end_time": end, "break_minutes": brk}


FULL_WEEK = [_day(d) for d in DAYS[:5]]


@pytest.fixture
def setup(client, owner):
    emp = _employee(client, owner)
    _link("employee@firma.pl", emp)
    return {"emp": emp, "e": role_headers(client, "EMPLOYEE"), "m": role_headers(client, "MANAGER"), "o": owner}


def _save(client, h, days, version=0, week=WEEK):
    return client.put(f"/api/v1/me/timesheets/{week}", headers=h, json={"version": version, "days": days})


def _submitted(client, s):
    r = _save(client, s["e"], FULL_WEEK)
    assert r.status_code == 200, r.text
    r = client.post(f"/api/v1/me/timesheets/{WEEK}/submit", headers=s["e"], json={"version": r.json()["version"]})
    assert r.status_code == 200, r.text
    return r.json()


def test_empty_week_has_calendar(client, setup):
    r = client.get(f"/api/v1/me/timesheets/{WEEK}", headers=setup["e"])
    assert r.status_code == 200, r.text
    t = r.json()
    assert t["id"] is None and t["status"] == "draft" and t["version"] == 0 and t["can_edit"]
    assert [c["scheduled"] for c in t["calendar"]] == [True] * 5 + [False] * 2
    assert t["calendar"][0]["start_time"] == "07:00:00"


def test_week_must_start_on_monday(client, setup):
    assert client.get("/api/v1/me/timesheets/2026-11-24", headers=setup["e"]).status_code == 422


def test_unlinked_account_404(client):
    assert client.get(f"/api/v1/me/timesheets/{WEEK}", headers=role_headers(client, "ADMIN")).status_code == 404


def test_save_computes_minutes_server_side(client, setup):
    r = _save(client, setup["e"], [_day(DAYS[0], "07:00", "16:00", 30), _day(DAYS[1], "22:00", "06:00")])
    assert r.status_code == 200, r.text
    t = r.json()
    assert [d["worked_minutes"] for d in t["days"]] == [510, 480]
    assert t["days"][1]["night_minutes"] == 480 and t["total_minutes"] == 990 and t["version"] == 1
    assert {"night_work", "daily_overtime"} <= {w["code"] for w in t["warnings"]}
    # zmiana dni: usunięcie i ponowny zapis tej samej daty
    r = _save(client, setup["e"], [_day(DAYS[1], "08:00", "16:00")], version=1)
    assert r.status_code == 200 and [d["work_date"] for d in r.json()["days"]] == [DAYS[1]]


def test_prefill_schedule_and_previous_week(client, setup):
    r = client.post(f"/api/v1/me/timesheets/{WEEK}/prefill", headers=setup["e"], json={"source": "schedule"})
    assert r.status_code == 200 and len(r.json()) == 5
    _save(client, setup["e"], [_day(DAYS[0], "06:00", "14:00"), _day(DAYS[1], kind="day_off", start=None, end=None)])
    r = client.post("/api/v1/me/timesheets/2026-11-30/prefill", headers=setup["e"], json={"source": "previous_week"})
    assert [(d["work_date"], d["start_time"]) for d in r.json()] == [("2026-11-30", "06:00:00"), ("2026-12-01", None)]


@pytest.mark.parametrize("days,msg", [
    ([_day("2026-11-30")], "spoza tygodnia"),
    ([_day(DAYS[0]), _day(DAYS[0])], "dwa razy"),
    ([_day(DAYS[0], "22:00", "06:00"), _day(DAYS[1], "05:00", "13:00")], "nakładają"),
    ([_day(DAYS[0], "07:00", "08:00", 60)], "Przerwa"),
    ([_day(DAYS[0], kind="sick", start=None, end=None)], "wnioskiem"),
])
def test_blocking_validation(client, setup, days, msg):
    r = _save(client, setup["e"], days)
    assert r.status_code == 422 and msg in r.json()["detail"]


def test_day_outside_cooperation(client, owner):
    emp = _employee(client, owner, valid_from="2026-11-25")
    _link("employee@firma.pl", emp)
    h = role_headers(client, "EMPLOYEE")
    r = _save(client, h, [_day(DAYS[0])])
    assert r.status_code == 422 and "poza okresem" in r.json()["detail"]
    r = client.get(f"/api/v1/me/timesheets/{WEEK}", headers=h).json()
    assert [c["scheduled"] for c in r["calendar"]][:5] == [False, False, True, True, True]


def test_version_conflict(client, setup):
    assert _save(client, setup["e"], [_day(DAYS[0])]).status_code == 200
    assert _save(client, setup["e"], [_day(DAYS[0])], version=0).status_code == 409


def test_submit_requires_scheduled_days(client, setup):
    v = _save(client, setup["e"], FULL_WEEK[:3]).json()["version"]
    r = client.post(f"/api/v1/me/timesheets/{WEEK}/submit", headers=setup["e"], json={"version": v})
    assert r.status_code == 422 and "26.11" in r.json()["detail"]


def test_submit_withdraw_flow(client, setup):
    t = _submitted(client, setup)
    assert t["status"] == "submitted" and not t["can_edit"]
    assert _save(client, setup["e"], FULL_WEEK, version=t["version"]).status_code == 409
    r = client.post(f"/api/v1/me/timesheets/{WEEK}/withdraw", headers=setup["e"], json={"version": t["version"]})
    assert r.status_code == 200 and r.json()["status"] == "draft"
    assert [x["action"] for x in r.json()["revisions"]] == ["withdraw", "submit"]


def test_manager_approves_team_timesheet(client, setup):
    t = _submitted(client, setup)
    lst = client.get("/api/v1/timesheets?status=submitted", headers=setup["m"]).json()
    assert [x["id"] for x in lst] == [t["id"]]
    d = client.get(f"/api/v1/timesheets/{t['id']}", headers=setup["m"]).json()
    assert d["can_approve"]
    r = client.post(f"/api/v1/timesheets/{t['id']}/approve", headers=setup["m"], json={"version": d["version"]})
    assert r.status_code == 200 and r.json()["status"] == "approved" and r.json()["approved_by"] == "Manager"
    # pracownik nie może już nic zmienić
    assert _save(client, setup["e"], FULL_WEEK, version=r.json()["version"]).status_code == 409


def test_employee_and_accountant_cannot_approve(client, setup):
    t = _submitted(client, setup)
    for role in ("EMPLOYEE", "ACCOUNTANT"):
        h = role_headers(client, role)
        assert client.post(f"/api/v1/timesheets/{t['id']}/approve", headers=h,
                           json={"version": t["version"]}).status_code == 403
    # księgowość widzi karty całej firmy
    assert len(client.get("/api/v1/timesheets", headers=role_headers(client, "ACCOUNTANT")).json()) == 1


def test_manager_out_of_scope_gets_404(client, setup):
    t = _submitted(client, setup)
    with SessionLocal() as db:
        u = db.query(User).filter_by(email="manager@firma.pl").one()
        db.add(User(company_id=u.company_id, email="m2@firma.pl", name="M2", role="MANAGER",
                    password_hash=u.password_hash, must_change_password=False))
        db.commit()
    h = login(client, "m2@firma.pl")
    assert client.get(f"/api/v1/timesheets/{t['id']}", headers=h).status_code == 404
    assert client.get("/api/v1/timesheets", headers=h).json() == []
    assert client.post(f"/api/v1/timesheets/{t['id']}/approve", headers=h,
                       json={"version": t["version"]}).status_code == 404


def test_cannot_approve_own_timesheet_except_owner(client, owner):
    emp = _employee(client, owner, first="Kierownik", manager_user_id=None)
    _link("manager@firma.pl", emp)
    m = role_headers(client, "MANAGER")
    v = _save(client, m, FULL_WEEK).json()["version"]
    t = client.post(f"/api/v1/me/timesheets/{WEEK}/submit", headers=m, json={"version": v}).json()
    assert client.post(f"/api/v1/timesheets/{t['id']}/approve", headers=m,
                       json={"version": t["version"]}).status_code == 403
    r = client.post(f"/api/v1/timesheets/{t['id']}/approve", headers=owner, json={"version": t["version"]})
    assert r.status_code == 200


def test_reject_then_employee_fixes(client, setup):
    t = _submitted(client, setup)
    r = client.post(f"/api/v1/timesheets/{t['id']}/reject", headers=setup["m"],
                    json={"version": t["version"], "reason": "", "type": "rejected"})
    assert r.status_code == 422
    r = client.post(f"/api/v1/timesheets/{t['id']}/reject", headers=setup["m"], json={
        "version": t["version"], "reason": "Środa – brak godzin wyjazdu", "type": "correction_requested",
        "days": [DAYS[2]]})
    assert r.status_code == 200
    t = client.get(f"/api/v1/me/timesheets/{WEEK}", headers=setup["e"]).json()
    assert t["status"] == "rejected" and "25.11" in t["rejection_reason"] and t["can_edit"]
    days = [*FULL_WEEK[:2], _day(DAYS[2], "06:00", "16:00", 30), *FULL_WEEK[3:]]
    t = _save(client, setup["e"], days, version=t["version"]).json()
    assert t["status"] == "draft" and t["revisions"][0]["action"] == "edit"
    r = client.post(f"/api/v1/me/timesheets/{WEEK}/submit", headers=setup["e"], json={"version": t["version"]})
    assert r.status_code == 200 and r.json()["rejection_reason"] is None


def test_correction_of_approved_requires_reason_and_keeps_snapshot(client, setup):
    t = _submitted(client, setup)
    t = client.post(f"/api/v1/timesheets/{t['id']}/approve", headers=setup["o"], json={"version": t["version"]}).json()
    days = [_day(DAYS[0], "07:00", "17:00"), *FULL_WEEK[1:]]
    r = client.put(f"/api/v1/timesheets/{t['id']}", headers=setup["m"], json={"version": t["version"], "days": days})
    assert r.status_code == 422
    r = client.put(f"/api/v1/timesheets/{t['id']}", headers=setup["m"],
                   json={"version": t["version"], "days": days, "reason": "Pracował dłużej – potwierdzone"})
    assert r.status_code == 200, r.text
    c = r.json()
    assert c["status"] == "approved" and c["total_minutes"] == 2400 + 120
    assert c["revisions"][0]["action"] == "correct" and c["revisions"][0]["reason"].startswith("Pracował")
    with SessionLocal() as db:
        rev = db.query(TimesheetRevision).filter_by(timesheet_id=t["id"], action="correct").one()
        assert rev.snapshot["days"][0]["end_time"] == "15:00"
        assert db.query(AuditLog).filter_by(action="correct", entity="timesheet").count() == 1


def test_bulk_approve_skips_warnings(client, owner, setup):
    t1 = _submitted(client, setup)
    emp2 = _employee(client, owner, first="Anna")
    _link("accountant@firma.pl", emp2)  # konto tylko do wpisania karty
    a = role_headers(client, "ACCOUNTANT")
    v = _save(client, a, [*FULL_WEEK, _day(DAYS[6])]).json()["version"]  # praca w niedzielę → ostrzeżenie
    t2 = client.post(f"/api/v1/me/timesheets/{WEEK}/submit", headers=a, json={"version": v}).json()
    assert t2["warnings"]
    r = client.post("/api/v1/timesheets/bulk-approve", headers=setup["m"], json={"ids": [t1["id"], t2["id"], 999]})
    assert r.json()["approved"] == [t1["id"]]
    assert {s["id"] for s in r.json()["skipped"]} == {t2["id"], 999}


def test_missing_timesheets(client, owner, setup):
    _employee(client, owner, first="Anna")
    names = [x["employee_name"] for x in client.get(f"/api/v1/timesheets/missing?week_start={WEEK}",
                                                    headers=setup["m"]).json()]
    assert names == ["Anna Testowy", "Jan Testowy"]
    _submitted(client, setup)
    names = [x["employee_name"] for x in client.get(f"/api/v1/timesheets/missing?week_start={WEEK}",
                                                    headers=setup["m"]).json()]
    assert names == ["Anna Testowy"]
    assert client.get(f"/api/v1/timesheets/missing?week_start={WEEK}",
                      headers=setup["e"]).status_code == 403


def test_contract_of_mandate_no_schedule_requirement(client, owner):
    emp = _employee(client, owner, contract_type="UZ")
    _link("employee@firma.pl", emp)
    h = role_headers(client, "EMPLOYEE")
    v = _save(client, h, [_day(DAYS[5], "08:00", "20:00")]).json()
    assert v["warnings"] == [] and v["total_minutes"] == 720
    r = client.post(f"/api/v1/me/timesheets/{WEEK}/submit", headers=h, json={"version": v["version"]})
    assert r.status_code == 200


def test_history_own(client, setup):
    _submitted(client, setup)
    r = client.get("/api/v1/me/timesheets", headers=setup["e"]).json()
    assert [(x["week_start"], x["status"], x["total_minutes"]) for x in r] == [(WEEK, "submitted", 2400)]


def test_uop_without_schedule_uses_company_schedule(client, setup):
    from app.employees.models import EmploymentTerms

    with SessionLocal() as db:
        db.query(EmploymentTerms).filter_by(employee_id=setup["emp"]).update({"schedule_id": None})
        db.commit()
    t = client.get(f"/api/v1/me/timesheets/{WEEK}", headers=setup["e"]).json()
    assert [c["scheduled"] for c in t["calendar"]] == [True] * 5 + [False] * 2
