"""Blokada miesiąca, miesięczna ewidencja, eksport i przypomnienia (etap 4c)."""

from datetime import date, timedelta

import pytest

from app.core.columns import now
from app.core.db import SessionLocal
from app.identity.models import User
from app.worktime.models import Timesheet
from tests.conftest import role_headers

MONTH = "2026-10"
START = "2026-10-19"                       # pracownik od poniedziałku 19.10 → tygodnie 19.10 i 26.10
W1, W2 = "2026-10-19", "2026-10-26"


def _uid(email):
    with SessionLocal() as db:
        return db.query(User).filter_by(email=email).one().id


def _link(email, employee_id):
    with SessionLocal() as db:
        db.query(User).filter_by(email=email).one().employee_id = employee_id
        db.commit()


def _days(week: str, n=5, start="07:00", end="15:00"):
    d0 = date.fromisoformat(week)
    return [{"work_date": str(d0 + timedelta(days=i)), "day_type": "work", "start_time": start, "end_time": end,
             "break_minutes": 0} for i in range(n)]


def _approve_week(client, s, week, days=None):
    r = client.put(f"/api/v1/me/timesheets/{week}", headers=s["e"], json={"version": 0, "days": days or _days(week)})
    assert r.status_code == 200, r.text
    r = client.post(f"/api/v1/me/timesheets/{week}/submit", headers=s["e"], json={"version": r.json()["version"]})
    assert r.status_code == 200, r.text
    ts = r.json()
    r = client.post(f"/api/v1/timesheets/{ts['id']}/approve", headers=s["m"], json={"version": ts["version"]})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def s(client, owner):
    r = client.post("/api/v1/employees", headers=owner, json={
        "first_name": "Jan", "last_name": "Kowalski", "cooperation_start": START,
        "terms": {"valid_from": START, "contract_type": "UOP", "manager_user_id": _uid("manager@firma.pl")}})
    assert r.status_code == 201, r.text
    _link("employee@firma.pl", r.json()["id"])
    return {"emp": r.json()["id"], "e": role_headers(client, "EMPLOYEE"), "m": role_headers(client, "MANAGER"),
            "o": owner, "a": role_headers(client, "ACCOUNTANT"), "adm": role_headers(client, "ADMIN")}


@pytest.fixture
def locked(client, s):
    t1 = _approve_week(client, s, W1)
    t2 = _approve_week(client, s, W2)
    r = client.post(f"/api/v1/periods/{MONTH}/lock", headers=s["adm"])
    assert r.status_code == 200, r.text
    return {**s, "t1": t1["id"], "t2": t2["id"]}


def test_status_lists_missing_weeks_and_blocks_lock(client, s):
    st = client.get(f"/api/v1/periods/{MONTH}", headers=s["adm"]).json()
    assert st["locked"] is False and st["past"] is True and st["can_lock"] is False
    assert [b["week_start"] for b in st["blockers"]] == [W1, W2]
    assert st["counts"]["missing"] == 2
    r = client.post(f"/api/v1/periods/{MONTH}/lock", headers=s["adm"])
    assert r.status_code == 409 and "(2)" in r.json()["detail"]


def test_submitted_card_blocks_lock(client, s):
    _approve_week(client, s, W1)
    r = client.put(f"/api/v1/me/timesheets/{W2}", headers=s["e"], json={"version": 0, "days": _days(W2)})
    client.post(f"/api/v1/me/timesheets/{W2}/submit", headers=s["e"], json={"version": r.json()["version"]})
    st = client.get(f"/api/v1/periods/{MONTH}", headers=s["adm"]).json()
    assert [(b["week_start"], b["status"]) for b in st["blockers"]] == [(W2, "submitted")]


def test_current_month_cannot_be_locked(client, s):
    m = date.today().strftime("%Y-%m")
    assert client.post(f"/api/v1/periods/{m}/lock", headers=s["adm"]).status_code == 422


def test_lock_generates_record_and_locks_cards(client, locked):
    s = locked
    st = client.get(f"/api/v1/periods/{MONTH}", headers=s["adm"]).json()
    assert st["locked"] and st["lock"]["locked_by"] == "Admin"
    [rec] = st["records"]
    assert rec["status"] == "generated" and rec["employee_name"] == "Jan Kowalski"
    assert rec["norm_minutes"] == 80 * 60 and rec["worked_minutes"] == 80 * 60 and rec["overtime_minutes"] == 0
    with SessionLocal() as db:
        assert db.get(Timesheet, s["t1"]).status == "locked"      # cały tydzień w październiku
        assert db.get(Timesheet, s["t2"]).status == "approved"    # 1.11 w listopadzie – niezablokowany
    d = client.get(f"/api/v1/time-records/{rec['id']}", headers=s["a"]).json()
    assert len(d["days"]) == 31 and d["days"][18]["kind"] == "praca" and d["days"][0]["kind"] == "poza zatrudnieniem"
    assert d["warnings"] == []
    assert client.post(f"/api/v1/periods/{MONTH}/lock", headers=s["adm"]).status_code == 409


def test_locked_days_are_read_only(client, locked):
    s = locked
    t1 = client.get(f"/api/v1/timesheets/{s['t1']}", headers=s["m"]).json()
    r = client.put(f"/api/v1/timesheets/{s['t1']}", headers=s["m"],
                    json={"version": t1["version"], "days": _days(W1, end="16:00"), "reason": "pomyłka"})
    assert r.status_code == 423
    t2 = client.get(f"/api/v1/timesheets/{s['t2']}", headers=s["m"]).json()
    assert t2["locked_dates"] == [f"2026-10-{d}" for d in range(26, 32)]
    r = client.put(f"/api/v1/timesheets/{s['t2']}", headers=s["m"],
                    json={"version": t2["version"], "days": _days(W2, end="16:00"), "reason": "pomyłka"})
    assert r.status_code == 423 and "26.10" in r.json()["detail"]
    sunday = {"work_date": "2026-11-01", "day_type": "work", "start_time": "08:00", "end_time": "12:00",
              "break_minutes": 0}
    r = client.put(f"/api/v1/timesheets/{s['t2']}", headers=s["m"],
                    json={"version": t2["version"], "days": _days(W2) + [sunday], "reason": "praca w niedzielę"})
    assert r.status_code == 200, r.text   # 1.11 należy do niezablokowanego listopada


def test_leave_in_locked_month_423(client, locked):
    s = locked
    types = {t["code"]: t["id"] for t in client.get("/api/v1/leave/types", headers=s["e"]).json()}
    r = client.post("/api/v1/me/leave/requests", headers=s["e"], json={
        "leave_type_id": types["BEZPLATNY"], "date_from": "2026-10-29", "date_to": "2026-10-29"})
    assert r.status_code == 423


def test_confirm_and_export(client, locked):
    s = locked
    rec = client.get(f"/api/v1/periods/{MONTH}", headers=s["a"]).json()["records"][0]
    pdf = client.get(f"/api/v1/time-records/{rec['id']}/export?format=pdf", headers=s["a"])
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    assert "ewidencja_2026-10_Jan_Kowalski.pdf" in pdf.headers["content-disposition"]
    xlsx = client.get(f"/api/v1/time-records/{rec['id']}/export?format=xlsx", headers=s["a"])
    assert xlsx.status_code == 200 and xlsx.content[:2] == b"PK"
    summary = client.get(f"/api/v1/periods/{MONTH}/export", headers=s["a"])
    assert summary.status_code == 200 and summary.content[:2] == b"PK"
    # pracownik nie widzi niepotwierdzonej
    assert client.get("/api/v1/me/time-records", headers=s["e"]).json() == []
    assert client.post(f"/api/v1/periods/{MONTH}/confirm-records", headers=s["a"]).json() == {"confirmed": 1}
    d = client.get(f"/api/v1/time-records/{rec['id']}", headers=s["a"]).json()
    assert d["status"] == "confirmed" and d["confirmed_by"] == "Accountant"
    assert client.post(f"/api/v1/time-records/{rec['id']}/confirm", headers=s["a"]).status_code == 409
    mine = client.get("/api/v1/me/time-records", headers=s["e"]).json()
    assert [m["id"] for m in mine] == [rec["id"]]
    own = client.get(f"/api/v1/me/time-records/{rec['id']}/export?format=pdf", headers=s["e"])
    assert own.status_code == 200 and own.content[:4] == b"%PDF"
    other = role_headers(client, "MANAGER")
    assert client.get(f"/api/v1/me/time-records/{rec['id']}/export", headers=other).status_code == 404


def test_unlock_requires_reason_and_supersedes(client, locked):
    s = locked
    assert client.post(f"/api/v1/periods/{MONTH}/unlock", headers=s["adm"], json={"reason": ""}).status_code == 422
    r = client.post(f"/api/v1/periods/{MONTH}/unlock", headers=s["adm"], json={"reason": "korekta godzin"})
    assert r.status_code == 200 and r.json() == {"locked": False, "superseded": 1}
    with SessionLocal() as db:
        assert db.get(Timesheet, s["t1"]).status == "approved"
    st = client.get(f"/api/v1/periods/{MONTH}", headers=s["adm"]).json()
    assert st["records"] == [] and st["history"][0]["unlock_reason"] == "korekta godzin" and st["can_lock"]
    t1 = client.get(f"/api/v1/timesheets/{s['t1']}", headers=s["m"]).json()
    r = client.put(f"/api/v1/timesheets/{s['t1']}", headers=s["m"],
                    json={"version": t1["version"], "days": _days(W1, end="17:00"), "reason": "nadgodziny"})
    assert r.status_code == 200, r.text
    assert client.post(f"/api/v1/periods/{MONTH}/lock", headers=s["adm"]).status_code == 200
    [rec] = client.get(f"/api/v1/periods/{MONTH}", headers=s["adm"]).json()["records"]
    assert rec["revision"] == 2 and rec["overtime_minutes"] == 10 * 60 and rec["overtime_50_minutes"] == 600


def test_permissions(client, locked):
    s = locked
    assert client.get(f"/api/v1/periods/{MONTH}", headers=s["m"]).status_code == 403
    assert client.get(f"/api/v1/periods/{MONTH}", headers=s["e"]).status_code == 403
    assert client.post(f"/api/v1/periods/{MONTH}/unlock", headers=s["a"], json={"reason": "abc"}).status_code == 403
    rec = client.get(f"/api/v1/periods/{MONTH}", headers=s["o"]).json()["records"][0]
    assert client.get(f"/api/v1/time-records/{rec['id']}", headers=s["m"]).status_code == 403


def test_reminders(client, s):
    # pracownik: brak kart za ostatnie tygodnie
    rem = client.get("/api/v1/me/reminders", headers=s["e"]).json()
    assert rem and all(r["kind"] == "timesheet_missing" for r in rem) and len(rem) == 4
    # przełożony: karta wysłana 3 dni temu
    r = client.put(f"/api/v1/me/timesheets/{W1}", headers=s["e"], json={"version": 0, "days": _days(W1)})
    client.post(f"/api/v1/me/timesheets/{W1}/submit", headers=s["e"], json={"version": r.json()["version"]})
    with SessionLocal() as db:
        ts = db.query(Timesheet).filter_by(employee_id=s["emp"]).one()
        ts.submitted_at = now() - timedelta(days=3)
        db.commit()
    kinds = [r["kind"] for r in client.get("/api/v1/me/reminders", headers=s["m"]).json()]
    assert "approvals_pending" in kinds and "period_unlocked" not in kinds
    kinds = [r["kind"] for r in client.get("/api/v1/me/reminders", headers=s["adm"]).json()]
    assert "period_unlocked" in kinds
