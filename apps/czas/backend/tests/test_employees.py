from datetime import date, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.core.db import SessionLocal
from app.employees.models import EmploymentTerms
from app.identity.models import User
from tests.conftest import login, role_headers

TODAY = date.today()
START = TODAY - timedelta(days=400)


def _uid(email):
    with SessionLocal() as db:
        return db.query(User).filter_by(email=email).one().id


def new_employee(client, h, first="Jan", last="Kowalski", **terms):
    t = {"valid_from": str(START), "contract_type": "UOP", "fte": "1", **terms}
    r = client.post("/api/v1/employees", headers=h, json={
        "first_name": first, "last_name": last, "cooperation_start": t["valid_from"], "terms": t})
    assert r.status_code == 201, r.text
    return r.json()


def test_create_and_detail(client, owner):
    team = client.post("/api/v1/org/teams", headers=owner, json={"name": "Montaż"}).json()
    pos = client.post("/api/v1/org/positions", headers=owner, json={"name": "Elektryk"}).json()
    e = new_employee(client, owner, team_id=team["id"], position_id=pos["id"], fte="0.5")
    assert e["status"] == "active" and e["team"] == "Montaż" and e["position"] == "Elektryk"
    assert e["current_terms"]["fte"] == "0.5000" and e["current_terms"]["leave_policy"] == "kodeks"
    assert e["current_terms"]["schedule_id"] is not None  # domyślny harmonogram firmy


def test_first_terms_must_start_with_cooperation(client, owner):
    r = client.post("/api/v1/employees", headers=owner, json={
        "first_name": "A", "last_name": "B", "cooperation_start": str(START),
        "terms": {"valid_from": str(START + timedelta(days=1)), "contract_type": "UOP"}})
    assert r.status_code == 422


def test_only_uop_and_uz_in_mvp(client, owner):
    r = client.post("/api/v1/employees", headers=owner, json={
        "first_name": "A", "last_name": "B", "cooperation_start": str(START),
        "terms": {"valid_from": str(START), "contract_type": "B2B"}})
    assert r.status_code == 422


def test_uz_normalized(client, owner):
    e = new_employee(client, owner, contract_type="UZ", fte="0.5", working_time_system="podstawowy")
    t = e["current_terms"]
    assert t["working_time_system"] == "brak" and t["fte"] == "1.0000" and t["leave_policy"] == "brak"
    assert t["requires_formal_record"] is True  # ewidencja liczby godzin zlecenia


def test_new_terms_keep_history(client, owner):
    e = new_employee(client, owner)
    change = TODAY - timedelta(days=30)
    r = client.post(f"/api/v1/employees/{e['id']}/terms", headers=owner, json={
        "valid_from": str(change), "contract_type": "UOP", "fte": "0.75", "change_reason": "aneks"})
    assert r.status_code == 201
    terms = client.get(f"/api/v1/employees/{e['id']}/terms", headers=owner).json()
    assert len(terms) == 2
    assert terms[0]["valid_to"] == str(change - timedelta(days=1)) and terms[0]["fte"] == "1.0000"
    assert terms[1]["valid_from"] == str(change) and terms[1]["valid_to"] is None
    # zmiana z datą wcześniejszą niż ostatnia – odrzucona (historii nie przepisujemy)
    r = client.post(f"/api/v1/employees/{e['id']}/terms", headers=owner, json={
        "valid_from": str(change - timedelta(days=5)), "contract_type": "UOP"})
    assert r.status_code == 409


def test_cancel_future_terms(client, owner):
    e = new_employee(client, owner)
    future = TODAY + timedelta(days=10)
    t = client.post(f"/api/v1/employees/{e['id']}/terms", headers=owner,
                    json={"valid_from": str(future), "contract_type": "UZ"}).json()
    assert client.delete(f"/api/v1/employees/{e['id']}/terms/{t['id']}", headers=owner).status_code == 204
    terms = client.get(f"/api/v1/employees/{e['id']}/terms", headers=owner).json()
    assert len(terms) == 1 and terms[0]["valid_to"] is None
    first = terms[0]["id"]
    assert client.delete(f"/api/v1/employees/{e['id']}/terms/{first}", headers=owner).status_code == 409


def test_database_rejects_overlapping_terms(client, owner):
    e = new_employee(client, owner)
    with SessionLocal() as db, pytest.raises(IntegrityError):
        t = db.query(EmploymentTerms).filter_by(employee_id=e["id"]).one()
        db.add(EmploymentTerms(company_id=t.company_id, employee_id=t.employee_id, valid_from=TODAY,
                               contract_type="UOP", fte=1))
        db.commit()


def test_end_cooperation(client, owner):
    e = new_employee(client, owner)
    client.post(f"/api/v1/employees/{e['id']}/account", headers=owner, json={"email": "jan@firma.pl"})
    end = TODAY - timedelta(days=1)
    r = client.post(f"/api/v1/employees/{e['id']}/end-cooperation", headers=owner,
                    json={"end_date": str(end), "reason": "rozwiązanie umowy"})
    assert r.status_code == 200 and r.json()["status"] == "ended"
    assert r.json()["current_terms"]["valid_to"] == str(end)
    with SessionLocal() as db:
        assert db.query(User).filter_by(email="jan@firma.pl").one().active is False


def test_account_link(client, owner):
    e = new_employee(client, owner)
    r = client.post(f"/api/v1/employees/{e['id']}/account", headers=owner, json={"email": "jan@firma.pl"})
    assert r.status_code == 201
    h = login(client, "jan@firma.pl", r.json()["initial_password"])
    assert client.get("/api/v1/me", headers=h).json()["employee_id"] == e["id"]
    again = client.post(f"/api/v1/employees/{e['id']}/account", headers=owner, json={"email": "x@firma.pl"})
    assert again.status_code == 409


def test_scope_manager_and_employee(client, owner):
    manager_id = _uid("manager@firma.pl")
    team = client.post("/api/v1/org/teams", headers=owner, json={"name": "A", "manager_user_id": manager_id}).json()
    in_team = new_employee(client, owner, "W", "Zespole", team_id=team["id"])
    direct = new_employee(client, owner, "Pod", "Kierownikiem", manager_user_id=manager_id)
    other = new_employee(client, owner, "Inny", "Pracownik")
    # konto pracownika powiązane z kartoteką „other”
    with SessionLocal() as db:
        db.query(User).filter_by(email="employee@firma.pl").one().employee_id = other["id"]
        db.commit()

    mgr = role_headers(client, "MANAGER")
    ids = {x["id"] for x in client.get("/api/v1/employees", headers=mgr).json()}
    assert ids == {in_team["id"], direct["id"]}
    assert client.get(f"/api/v1/employees/{other['id']}", headers=mgr).status_code == 404
    assert client.get(f"/api/v1/employees/{in_team['id']}", headers=mgr).status_code == 200

    emp = role_headers(client, "EMPLOYEE")
    assert [x["id"] for x in client.get("/api/v1/employees", headers=emp).json()] == [other["id"]]
    assert client.get(f"/api/v1/employees/{in_team['id']}", headers=emp).status_code == 404
    names = {x["last_name"] for x in client.get("/api/v1/employees/directory", headers=emp).json()}
    assert names == {"Zespole", "Kierownikiem", "Pracownik"}

    acc = role_headers(client, "ACCOUNTANT")
    assert len(client.get("/api/v1/employees", headers=acc).json()) == 3


def test_scope_follows_dates(client, owner):
    """Pracownik przeniesiony do zespołu od przyszłego miesiąca nie jest jeszcze widoczny dla kierownika."""
    manager_id = _uid("manager@firma.pl")
    team = client.post("/api/v1/org/teams", headers=owner, json={"name": "B", "manager_user_id": manager_id}).json()
    e = new_employee(client, owner)
    client.post(f"/api/v1/employees/{e['id']}/terms", headers=owner, json={
        "valid_from": str(TODAY + timedelta(days=20)), "contract_type": "UOP", "team_id": team["id"]})
    mgr = role_headers(client, "MANAGER")
    assert client.get("/api/v1/employees", headers=mgr).json() == []


def test_pay_only_owner(client, owner):
    e = new_employee(client, owner)
    body = {"pay_kind": "hourly", "amount": "22", "currency": "EUR", "valid_from": str(START)}
    for role in ("ADMIN", "MANAGER", "EMPLOYEE", "ACCOUNTANT"):
        h = role_headers(client, role)
        assert client.get(f"/api/v1/employees/{e['id']}/pay-terms", headers=h).status_code == 403
        assert client.post(f"/api/v1/employees/{e['id']}/pay-terms", headers=h, json=body).status_code == 403
    assert client.post(f"/api/v1/employees/{e['id']}/pay-terms", headers=owner, json=body).status_code == 201
    # pola płacowe nie pojawiają się w kartotece dla innych ról
    detail = client.get(f"/api/v1/employees/{e['id']}", headers=role_headers(client, "ADMIN")).text
    assert "amount" not in detail and "EUR" not in detail


def test_pay_history_and_currency_change(client, owner):
    e = new_employee(client, owner)
    url = f"/api/v1/employees/{e['id']}/pay-terms"
    assert client.post(url, headers=owner, json={
        "pay_kind": "hourly", "amount": "100", "currency": "PLN", "valid_from": str(START)}).status_code == 201
    change = TODAY - timedelta(days=10)
    r = client.post(url, headers=owner, json={
        "pay_kind": "monthly", "amount": "2000", "currency": "EUR", "cost_hourly_rate": "13.5",
        "valid_from": str(change)})
    assert r.status_code == 201
    rows = client.get(url, headers=owner).json()
    assert [(x["currency"], x["status"]) for x in rows] == [("PLN", "superseded"), ("EUR", "active")]
    assert rows[0]["valid_to"] == str(change - timedelta(days=1))
    assert rows[1]["unit"] == "month" and rows[1]["cost_hourly_rate"] == "13.5000"
    # stała dopłata obok podstawy
    assert client.post(url, headers=owner, json={
        "component": "fixed", "pay_kind": "monthly", "amount": "300", "currency": "PLN",
        "valid_from": str(change), "label": "dodatek funkcyjny"}).status_code == 201


def test_pay_validation(client, owner):
    e = new_employee(client, owner)
    url = f"/api/v1/employees/{e['id']}/pay-terms"
    inactive = {"pay_kind": "hourly", "amount": "10", "currency": "JPY", "valid_from": str(START)}
    assert client.post(url, headers=owner, json=inactive).status_code == 422
    before = {"pay_kind": "hourly", "amount": "10", "currency": "PLN", "valid_from": str(START - timedelta(days=1))}
    assert client.post(url, headers=owner, json=before).status_code == 422
    redundant = {"pay_kind": "hourly", "amount": "10", "currency": "PLN", "valid_from": str(START),
                 "cost_hourly_rate": "12"}
    assert client.post(url, headers=owner, json=redundant).status_code == 422


def test_cancel_future_pay_restores_previous(client, owner):
    e = new_employee(client, owner)
    url = f"/api/v1/employees/{e['id']}/pay-terms"
    client.post(url, headers=owner, json={"pay_kind": "hourly", "amount": "30", "currency": "PLN",
                                          "valid_from": str(START)})
    future = client.post(url, headers=owner, json={"pay_kind": "hourly", "amount": "35", "currency": "PLN",
                                                   "valid_from": str(TODAY + timedelta(days=5))}).json()
    assert client.delete(f"{url}/{future['id']}", headers=owner).status_code == 204
    rows = client.get(url, headers=owner).json()
    assert [(x["amount"], x["status"], x["valid_to"]) for x in rows] == [
        ("30.0000", "active", None), ("35.0000", "cancelled", None)]


def test_history_hides_pay_from_admin(client, owner):
    e = new_employee(client, owner)
    client.post(f"/api/v1/employees/{e['id']}/pay-terms", headers=owner, json={
        "pay_kind": "hourly", "amount": "30", "currency": "PLN", "valid_from": str(START)})
    admin = role_headers(client, "ADMIN")
    assert {x["entity"] for x in client.get(f"/api/v1/employees/{e['id']}/history", headers=admin).json()} == {
        "employee"}
    assert "pay_terms" in {x["entity"] for x in client.get(f"/api/v1/employees/{e['id']}/history",
                                                           headers=owner).json()}


def test_schedules(client, owner):
    schedules = client.get("/api/v1/org/schedules", headers=owner).json()
    assert schedules[0]["name"] == "Pn–Pt 7:00–15:00" and len(schedules[0]["days"]) == 7
    bad = {"name": "X", "days": [{"day_index": 0, "is_working": True}]}
    assert client.post("/api/v1/org/schedules", headers=owner, json=bad).status_code == 422


def test_email_check_warns_about_same_email_in_other_files(client, owner):
    a = new_employee(client, owner, "Anna", "Nowak")
    b = new_employee(client, owner, "Adam", "Nowak")
    assert client.patch(f"/api/v1/employees/{a['id']}", headers=owner,
                        json={"email": "Biuro@Firma.pl"}).status_code == 200
    r = client.get("/api/v1/employees/email-check", headers=owner, params={"email": " biuro@firma.pl "})
    assert r.status_code == 200
    assert [d["name"] for d in r.json()["duplicates"]] == ["Anna Nowak"]
    # własna kartoteka nie jest „duplikatem”
    r = client.get("/api/v1/employees/email-check", headers=owner,
                   params={"email": "biuro@firma.pl", "exclude_id": a["id"]})
    assert r.json()["duplicates"] == []
    # zapis drugiej kartoteki z tym samym e-mailem nie jest blokowany – tylko ostrzeżenie
    assert client.patch(f"/api/v1/employees/{b['id']}", headers=owner,
                        json={"email": "biuro@firma.pl"}).status_code == 200
    r = client.get("/api/v1/employees/email-check", headers=owner,
                   params={"email": "biuro@firma.pl", "exclude_id": b["id"]})
    assert [d["id"] for d in r.json()["duplicates"]] == [a["id"]]
    assert client.get("/api/v1/employees/email-check", headers=owner, params={"email": ""}).json() == {"duplicates": []}


def test_email_check_requires_employee_manage(client, owner):
    h = role_headers(client, "EMPLOYEE")
    r = client.get("/api/v1/employees/email-check", headers=h, params={"email": "x@firma.pl"})
    assert r.status_code == 403
