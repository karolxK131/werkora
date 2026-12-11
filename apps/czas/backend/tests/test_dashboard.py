"""Pulpit szefa i kadr: godziny, nadgodziny (szacunek i z ewidencji), koszty tylko dla szefa, budżety, dostęp."""

import pytest

from tests.conftest import role_headers
from tests.test_costs import _nbp
from tests.test_periods import MONTH, START, W1, W2, _approve_week, _days, _link, _uid


@pytest.fixture
def s(client, owner):
    r = client.post("/api/v1/employees", headers=owner, json={
        "first_name": "Jan", "last_name": "Kowalski", "cooperation_start": START,
        "terms": {"valid_from": START, "contract_type": "UOP", "manager_user_id": _uid("manager@firma.pl")}})
    emp = r.json()["id"]
    _link("employee@firma.pl", emp)
    client.post(f"/api/v1/employees/{emp}/pay-terms", headers=owner, json={
        "pay_kind": "hourly", "amount": "22", "currency": "EUR", "valid_from": START, "employer_cost_factor": "1.2"})
    s = {"emp": emp, "e": role_headers(client, "EMPLOYEE"), "m": role_headers(client, "MANAGER"), "o": owner,
         "adm": role_headers(client, "ADMIN"), "a": role_headers(client, "ACCOUNTANT")}
    _approve_week(client, s, W1, _days(W1, start="07:00", end="17:00"))   # 5 × 10 h → 10 h nadgodzin dobowych
    _approve_week(client, s, W2)
    return s


def test_access_by_role(client, s):
    for role in ("MANAGER", "EMPLOYEE"):
        assert client.get("/api/v1/dashboard", headers=role_headers(client, role)).status_code == 403
    a = client.get(f"/api/v1/dashboard?month={MONTH}", headers=s["a"]).json()
    assert a["costs"] is None                       # D-06: księgowość bez kwot
    assert a["today"]["employees_active"] >= 1


def test_month_hours_overtime_and_costs(client, s):
    _nbp("2026-10-30", "4.25")
    d = client.get(f"/api/v1/dashboard?month={MONTH}", headers=s["o"]).json()
    assert d["locked"] is False and d["pending_timesheets"] == 0
    assert d["hours"] == {"worked_minutes": 90 * 60, "approved_minutes": 90 * 60}
    ot = d["overtime"]
    assert ot["source"] == "estimate" and ot["overtime_minutes"] == 10 * 60
    assert ot["by_employee"] == [{"employee_name": "Jan Kowalski", "minutes": 600}]
    assert d["costs"]["status"] == "provisional" and d["costs"]["missing_rates"] == []
    assert d["costs"]["amount_pln"] == "8415.00"            # 90 h × 22 EUR × 4,25
    # po blokadzie: nadgodziny z ewidencji, koszty zamrożone
    assert client.post(f"/api/v1/periods/{MONTH}/lock", headers=s["adm"]).status_code == 200
    d = client.get(f"/api/v1/dashboard?month={MONTH}", headers=s["o"]).json()
    assert d["locked"] and d["overtime"]["source"] == "records" and d["overtime"]["overtime_minutes"] == 600
    assert d["costs"]["status"] == "frozen" and d["costs"]["amount_pln"] == "8415.00"


def test_missing_rate_is_reported_without_fetch(client, s):
    d = client.get(f"/api/v1/dashboard?month={MONTH}", headers=s["o"]).json()
    assert d["costs"]["missing_rates"] == ["EUR"]


def test_budget_and_overdue_tasks(client, s):
    p = client.post("/api/v1/projects", headers=s["m"], json={"name": "Hala A", "budget_minutes": 60}).json()["id"]
    client.post(f"/api/v1/projects/{p}/members", headers=s["m"], json={"employee_id": s["emp"]})
    client.post(f"/api/v1/projects/{p}/tasks", headers=s["m"], json={"title": "Stare", "due_date": "2026-01-02"})
    t = client.get("/api/v1/dashboard", headers=s["o"]).json()["today"]
    assert t["tasks_overdue"] == 1 and t["projects_budget"] == []     # brak godzin na projekcie
    assert t["timesheets_submitted"] == 0 and t["absent_today"] == []
