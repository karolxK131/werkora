"""Urlopy: słownik, wymiar i saldo, wnioski, akceptacja, choroba przez kadry, karta czasu, kalendarz."""

from datetime import date

import pytest

from app.core.db import SessionLocal
from app.identity.models import User
from app.worktime.models import TimesheetDay
from tests.conftest import login, role_headers

START = date(2026, 1, 5)
MON = "2027-03-01"          # tydzień bez świąt
FRI = "2027-03-05"


def _uid(email):
    with SessionLocal() as db:
        return db.query(User).filter_by(email=email).one().id


def _link(email, employee_id):
    with SessionLocal() as db:
        db.query(User).filter_by(email=email).one().employee_id = employee_id
        db.commit()


def _employee(client, owner, first="Jan", start=START, **terms):
    t = {"valid_from": str(start), "contract_type": "UOP", "manager_user_id": _uid("manager@firma.pl"), **terms}
    r = client.post("/api/v1/employees", headers=owner, json={
        "first_name": first, "last_name": "Testowy", "cooperation_start": t["valid_from"], "terms": t})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _types(client, h):
    return {t["code"]: t["id"] for t in client.get("/api/v1/leave/types", headers=h).json()}


@pytest.fixture
def s(client, owner):
    emp = _employee(client, owner)
    _link("employee@firma.pl", emp)
    e = role_headers(client, "EMPLOYEE")
    return {"emp": emp, "e": e, "m": role_headers(client, "MANAGER"), "o": owner,
            "a": role_headers(client, "ACCOUNTANT"), "t": _types(client, e)}


def _req(client, s, code="WYPOCZYNKOWY", date_from=MON, date_to=FRI, **kw):
    return client.post("/api/v1/me/leave/requests", headers=s["e"], json={
        "leave_type_id": s["t"][code], "date_from": date_from, "date_to": date_to, **kw})


def _bal(client, s, year=2027):
    return {b["code"]: b for b in client.get(f"/api/v1/me/leave/balances?year={year}", headers=s["e"]).json()}


def test_types_seeded(client, s):
    assert {"WYPOCZYNKOWY", "NA_ZADANIE", "CHOROBA", "WOLNE_UMOWNE"} <= set(s["t"])


def test_balances_full_time(client, s):
    b = _bal(client, s)
    assert b["WYPOCZYNKOWY"]["entitled_minutes"] == 20 * 480 and b["WYPOCZYNKOWY"]["remaining_minutes"] == 9600
    assert b["NA_ZADANIE"]["limit_days"] == 4 and "WOLNE_UMOWNE" not in b


def test_preview_skips_weekend(client, s):
    r = client.post("/api/v1/me/leave/requests/preview", headers=s["e"], json={
        "leave_type_id": s["t"]["WYPOCZYNKOWY"], "date_from": MON, "date_to": "2027-03-07"})
    assert r.status_code == 200, r.text
    assert r.json()["working_days"] == 5 and r.json()["total_minutes"] == 2400


def test_request_approve_fills_timesheet(client, s):
    r = _req(client, s, reason="Wyjazd")
    assert r.status_code == 201 and r.json()["status"] == "submitted"
    rid = r.json()["id"]
    pending = client.get("/api/v1/leave/requests?status=submitted", headers=s["m"]).json()
    assert [x["id"] for x in pending] == [rid] and pending[0]["can_decide"]
    assert pending[0]["balance"]["remaining_minutes"] == 9600 - 2400  # zaplanowane wliczone
    r = client.post(f"/api/v1/leave/requests/{rid}/approve", headers=s["m"])
    assert r.status_code == 200 and r.json()["status"] == "approved"
    assert _bal(client, s)["WYPOCZYNKOWY"]["used_minutes"] == 2400
    t = client.get(f"/api/v1/me/timesheets/{MON}", headers=s["e"]).json()
    assert [d["day_type"] for d in t["days"]] == ["leave"] * 5 and all(d["leave_request_id"] for d in t["days"])
    # pracownik nie wpisze godzin w dniu z wniosku (czytelny komunikat zamiast cichego pominięcia – B13)
    r = client.put(f"/api/v1/me/timesheets/{MON}", headers=s["e"], json={"version": t["version"], "days": [
        {"work_date": MON, "day_type": "work", "start_time": "07:00", "end_time": "15:00"}]})
    assert r.status_code == 422 and "wniosk" in r.json()["detail"]
    # zapis bez zmian dni z wniosku (typ „urlop”) przechodzi, a kartę można wysłać (dni robocze uzupełnione)
    r = client.put(f"/api/v1/me/timesheets/{MON}", headers=s["e"], json={"version": t["version"], "days": [
        {"work_date": MON, "day_type": "leave"}]})
    assert r.status_code == 200, r.text
    assert r.json()["days"][0]["day_type"] == "leave" and len(r.json()["days"]) == 5
    r = client.post(f"/api/v1/me/timesheets/{MON}/submit", headers=s["e"], json={"version": r.json()["version"]})
    assert r.status_code == 200, r.text


def test_overlap_and_worked_days_conflict(client, s):
    assert _req(client, s).status_code == 201
    assert _req(client, s, date_from=FRI, date_to="2027-03-08").status_code == 409
    client.put("/api/v1/me/timesheets/2027-03-08", headers=s["e"], json={"version": 0, "days": [
        {"work_date": "2027-03-09", "day_type": "work", "start_time": "07:00", "end_time": "15:00"}]})
    r = _req(client, s, date_from="2027-03-09", date_to="2027-03-09")
    assert r.status_code == 409 and "godziny pracy" in r.json()["detail"]


def test_insufficient_balance(client, s):
    r = _req(client, s, date_from="2027-04-01", date_to="2027-05-31")
    assert r.status_code == 422 and "Za mało" in r.json()["detail"]


def test_on_demand_limit_and_consumes_annual(client, s):
    r = _req(client, s, code="NA_ZADANIE", date_from=MON, date_to=FRI)
    assert r.status_code == 422 and "Limit" in r.json()["detail"]
    r = _req(client, s, code="NA_ZADANIE", date_from=MON, date_to="2027-03-02")
    client.post(f"/api/v1/leave/requests/{r.json()['id']}/approve", headers=s["m"])
    b = _bal(client, s)
    assert b["NA_ZADANIE"]["used_days"] == 2 and b["WYPOCZYNKOWY"]["used_minutes"] == 960


def test_sick_leave_only_by_staff(client, s):
    assert _req(client, s, code="CHOROBA").status_code == 403
    r = client.post("/api/v1/leave/requests", headers=s["a"], json={
        "employee_id": s["emp"], "leave_type_id": s["t"]["CHOROBA"], "date_from": MON, "date_to": "2027-03-10"})
    assert r.status_code == 201 and r.json()["status"] == "approved" and r.json()["working_days"] == 8
    with SessionLocal() as db:
        assert {d.day_type for d in db.query(TimesheetDay).all()} == {"sick"}
    assert client.post("/api/v1/leave/requests", headers=s["m"], json={
        "employee_id": s["emp"], "leave_type_id": s["t"]["CHOROBA"], "date_from": MON,
        "date_to": MON}).status_code == 403


def test_t12_half_time(client, owner):
    emp = _employee(client, owner, fte="0.5")
    _link("employee@firma.pl", emp)
    h = role_headers(client, "EMPLOYEE")
    t = _types(client, h)
    b = client.get("/api/v1/me/leave/balances?year=2027", headers=h).json()
    assert b[0]["entitled_minutes"] == 10 * 480 and b[0]["day_minutes"] == 240
    r = client.post("/api/v1/me/leave/requests/preview", headers=h, json={
        "leave_type_id": t["WYPOCZYNKOWY"], "date_from": MON, "date_to": MON})
    assert r.json()["total_minutes"] == 240


def test_partial_day(client, s):
    r = _req(client, s, code="OPIEKA_188", date_from=MON, date_to=MON, partial_minutes=240)
    assert r.status_code == 201 and r.json()["total_minutes"] == 240
    assert _req(client, s, code="OPIEKA_188", date_from="2027-03-02", date_to="2027-03-03",
                partial_minutes=60).status_code == 422


def test_cancel_rules(client, s):
    rid = _req(client, s).json()["id"]
    client.post(f"/api/v1/leave/requests/{rid}/approve", headers=s["m"])
    r = client.post(f"/api/v1/leave/requests/{rid}/cancel", headers=s["e"], json={})
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert client.get(f"/api/v1/me/timesheets/{MON}", headers=s["e"]).json()["days"] == []
    # urlop rozpoczęty: pracownik nie anuluje, przełożony – z powodem
    past = client.post("/api/v1/leave/requests", headers=s["a"], json={
        "employee_id": s["emp"], "leave_type_id": s["t"]["WYPOCZYNKOWY"], "date_from": "2026-11-02",
        "date_to": "2026-11-03"}).json()["id"]
    assert client.post(f"/api/v1/leave/requests/{past}/cancel", headers=s["e"], json={}).status_code == 409
    assert client.post(f"/api/v1/leave/requests/{past}/cancel", headers=s["m"], json={}).status_code == 422
    assert client.post(f"/api/v1/leave/requests/{past}/cancel", headers=s["m"],
                       json={"comment": "Pracował – potwierdzone"}).status_code == 200


def test_reject_requires_comment(client, s):
    rid = _req(client, s).json()["id"]
    assert client.post(f"/api/v1/leave/requests/{rid}/reject", headers=s["m"], json={"comment": ""}).status_code == 422
    r = client.post(f"/api/v1/leave/requests/{rid}/reject", headers=s["m"], json={"comment": "Termin zajęty"})
    assert r.json()["status"] == "rejected" and r.json()["decided_by"] == "Manager"


def test_scope_and_own_request(client, owner, s):
    rid = _req(client, s).json()["id"]
    with SessionLocal() as db:
        u = db.query(User).filter_by(email="manager@firma.pl").one()
        db.add(User(company_id=u.company_id, email="m2@firma.pl", name="M2", role="MANAGER",
                    password_hash=u.password_hash, must_change_password=False))
        db.commit()
    m2 = login(client, "m2@firma.pl")
    assert client.post(f"/api/v1/leave/requests/{rid}/approve", headers=m2).status_code == 404
    assert client.post(f"/api/v1/leave/requests/{rid}/approve", headers=s["e"]).status_code == 403
    # kierownik nie zatwierdza własnego wniosku
    memp = _employee(client, owner, first="Kierownik", manager_user_id=None)
    _link("manager@firma.pl", memp)
    m = role_headers(client, "MANAGER")
    own = client.post("/api/v1/me/leave/requests", headers=m, json={
        "leave_type_id": s["t"]["WYPOCZYNKOWY"], "date_from": MON, "date_to": MON}).json()["id"]
    assert client.post(f"/api/v1/leave/requests/{own}/approve", headers=m).status_code == 403
    assert client.post(f"/api/v1/leave/requests/{own}/approve", headers=owner).status_code == 200


def test_calendar_hides_type_for_team_mates(client, owner, s):
    team = client.post("/api/v1/org/teams", headers=owner, json={"name": "Montaż"}).json()["id"]
    other = _employee(client, owner, first="Anna", team_id=team)
    client.post(f"/api/v1/employees/{s['emp']}/terms", headers=owner, json={
        "valid_from": "2026-02-01", "contract_type": "UOP", "team_id": team,
        "manager_user_id": _uid("manager@firma.pl")})
    client.post("/api/v1/leave/requests", headers=s["a"], json={
        "employee_id": other, "leave_type_id": s["t"]["CHOROBA"], "date_from": MON, "date_to": FRI})
    cal = client.get(f"/api/v1/leave/calendar?from={MON}&to=2027-03-31", headers=s["e"]).json()
    assert [(c["employee_name"], c["leave_type"]) for c in cal] == [("Anna Testowy", None)]
    cal = client.get(f"/api/v1/leave/calendar?from={MON}&to=2027-03-31", headers=s["m"]).json()
    assert cal[0]["leave_type"] == "Choroba (L4)"


def test_entitlements_by_staff(client, s):
    assert client.get("/api/v1/leave/entitlements?year=2027", headers=s["m"]).status_code == 403
    rows = client.get("/api/v1/leave/entitlements?year=2027", headers=s["a"]).json()
    ent = rows[0]
    assert ent["calculation"]["wymiar_bazowy_dni"] == 20 and ent["status"] == "calculated"
    r = client.patch(f"/api/v1/leave/entitlements/{ent['id']}", headers=s["a"], json={"adjustment_minutes": 480})
    assert r.status_code == 422
    r = client.patch(f"/api/v1/leave/entitlements/{ent['id']}", headers=s["a"],
                     json={"adjustment_minutes": 480, "reason": "Staż z zaświadczenia ZUS", "confirm": True})
    assert r.status_code == 200 and r.json()["remaining_minutes"] == 10080 and r.json()["status"] == "confirmed"
    assert client.post("/api/v1/leave/entitlements/calculate", headers=s["a"],
                       json={"year": 2027}).json()["skipped_confirmed"] == 1


def test_carry_over_manual_at_start_then_from_previous_year(client, s):
    rows = client.get("/api/v1/leave/entitlements?year=2026", headers=s["a"]).json()
    assert rows[0]["carry_manual"]
    r = client.patch(f"/api/v1/leave/entitlements/{rows[0]['id']}", headers=s["a"],
                     json={"carried_over_minutes": 2400, "reason": "Saldo z 2025 r. wg kadr"})
    assert r.status_code == 200 and r.json()["carried_over_minutes"] == 2400
    b = _bal(client, s, 2027)["WYPOCZYNKOWY"]
    assert b["carried_over_minutes"] == 9600 + 2400   # niewykorzystany urlop 2026 przechodzi na 2027


def test_contract_of_mandate(client, owner):
    emp = _employee(client, owner, contract_type="UZ", contractual_leave_days=12)
    _link("employee@firma.pl", emp)
    h = role_headers(client, "EMPLOYEE")
    t = _types(client, h)
    b = {x["code"]: x for x in client.get("/api/v1/me/leave/balances?year=2027", headers=h).json()}
    assert set(b) == {"WOLNE_UMOWNE"} and b["WOLNE_UMOWNE"]["entitled_minutes"] == 12 * 480
    r = client.post("/api/v1/me/leave/requests", headers=h, json={
        "leave_type_id": t["WYPOCZYNKOWY"], "date_from": MON, "date_to": MON})
    assert r.status_code == 422
