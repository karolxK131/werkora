"""Poprawki z testu 15.12 (raport modułu Czas pracy B1–B23, U1–U5, D1–D7; runda 2; test na dużych danych)."""

from datetime import date, timedelta

import pytest

from app.core.db import SessionLocal
from app.identity.models import User
from app.worktime import service as ts_service
from tests.conftest import role_headers
from tests.test_timesheets import WEEK, _day, _employee, _link, _save, _uid

TODAY = date.today()
THIS_MONDAY = TODAY - timedelta(days=TODAY.weekday())


@pytest.fixture
def s(client, owner):
    emp = _employee(client, owner)
    _link("employee@firma.pl", emp)
    return {"emp": emp, "e": role_headers(client, "EMPLOYEE"), "m": role_headers(client, "MANAGER"), "o": owner}


# ---------------- karta: godziny ----------------


def test_same_start_and_end_is_rejected(client, s):  # B1
    r = _save(client, s["e"], [_day("2026-11-23", "08:00", "08:00")])
    assert r.status_code == 422 and "taka sama" in r.json()["detail"]


def test_long_day_warns(client, s):  # B1: 16:00–08:00 = 16 h → ostrzeżenie
    r = _save(client, s["e"], [_day("2026-11-23", "16:00", "08:00")])
    assert r.status_code == 200
    assert "long_day" in {w["code"] for w in r.json()["warnings"]}


def test_nonexistent_dst_hour_rejected(client, s):  # B4: 02:15–02:45 w dniu przejścia na czas letni
    r = _save(client, s["e"], [_day("2027-03-28", "02:15", "02:45")], week="2027-03-22")
    assert r.status_code == 422 and "nie istnieje" in r.json()["detail"]


def test_holiday_type_only_on_public_holiday(client, s):  # B2
    r = _save(client, s["e"], [_day("2026-11-23", kind="holiday")])
    assert r.status_code == 422 and "ustawowo" in r.json()["detail"]
    r = _save(client, s["e"], [_day("2026-11-11", kind="holiday")], week="2026-11-09")
    assert r.status_code == 200, r.text


def test_horizon_limit(client, s, monkeypatch):  # B3, B14
    monkeypatch.setattr(ts_service, "MAX_WEEKS_AHEAD", 4)
    far = THIS_MONDAY + timedelta(days=7 * 20)
    r = _save(client, s["e"], [_day(str(far))], week=str(far))
    assert r.status_code == 422 and "daleko w przyszłość" in r.json()["detail"]
    near = THIS_MONDAY + timedelta(days=7 * 2)
    assert _save(client, s["e"], [_day(str(near))], week=str(near)).status_code == 200


def test_history_hides_empty_drafts(client, s):  # D4
    _save(client, s["e"], [], week="2026-11-23")
    assert client.get("/api/v1/me/timesheets", headers=s["e"]).json() == []
    _save(client, s["e"], [_day("2026-11-30")], week="2026-11-30")
    assert [x["week_start"] for x in client.get("/api/v1/me/timesheets", headers=s["e"]).json()] == ["2026-11-30"]


def test_submit_message_hints_day_off(client, s):  # U1
    _save(client, s["e"], [_day("2026-11-23")])
    r = client.post(f"/api/v1/me/timesheets/{WEEK}/submit", headers=s["e"], json={"version": 1})
    assert r.status_code == 422 and "Wolne" in r.json()["detail"]


def test_polish_validation_messages(client, s):
    r = client.put(f"/api/v1/me/timesheets/{WEEK}", headers=s["e"], json={"version": -1, "days": []})
    assert r.status_code == 422
    assert "Value error" not in r.json()["detail"] and "pydantic" not in r.json()["detail"]
    r = client.post("/api/v1/projects", headers=s["o"], json={
        "name": "X", "start_date": "2026-05-02", "end_date": "2026-05-01"})
    assert r.status_code == 422 and "Value error" not in r.json()["detail"] and "wcześniejsza" in r.json()["detail"]
    r = client.post("/api/v1/projects", headers=s["o"], json={"name": "X", "budget_minutes": -5})
    assert r.status_code == 422 and "nie może być mniejsza" in r.json()["detail"]


# ---------------- kolejka zatwierdzania ----------------


def test_manager_own_cards_not_in_queue_and_pagination(client, owner):  # B22, B4 (dane)
    emp = _employee(client, owner, first="Kierownik")
    _link("manager@firma.pl", emp)
    m = role_headers(client, "MANAGER")
    assert _save(client, m, [_day("2026-11-23")]).status_code == 200
    r = client.get("/api/v1/timesheets", headers=m)
    assert r.status_code == 200 and r.json() == [] and r.headers["x-total-count"] == "0"
    # szef widzi własne karty
    other = _employee(client, owner, first="Anna")
    assert other != emp
    r = client.get("/api/v1/timesheets?limit=1&offset=0", headers=owner)
    assert r.headers["x-total-count"] == "1" and len(r.json()) == 1


def test_list_not_silently_truncated(client, s):
    from app.worktime.models import Timesheet

    with SessionLocal() as db:
        for i in range(320):
            db.add(Timesheet(company_id=1, employee_id=s["emp"], week_start=date(2020, 1, 6) + timedelta(days=7 * i),
                             status="submitted", version=1))
        db.commit()
    r = client.get("/api/v1/timesheets?status=submitted&limit=300", headers=s["o"])
    assert len(r.json()) == 300 and r.headers["x-total-count"] == "320"
    r2 = client.get("/api/v1/timesheets?status=submitted&limit=300&offset=300", headers=s["o"])
    assert len(r2.json()) == 20


# ---------------- stawki i warunki ----------------


def _pay(client, h, emp, amount, valid_from, kind="hourly"):
    return client.post(f"/api/v1/employees/{emp}/pay-terms", headers=h, json={
        "pay_kind": kind, "amount": str(amount), "currency": "PLN", "valid_from": valid_from})


def test_cancel_retroactive_pay_with_reason_and_history(client, s):  # B10
    o, emp = s["o"], s["emp"]
    ok = _pay(client, o, emp, 30, "2026-01-05").json()
    bad = _pay(client, o, emp, 100, str(TODAY - timedelta(days=3))).json()
    r = client.delete(f"/api/v1/employees/{emp}/pay-terms/{bad['id']}", headers=o)
    assert r.status_code == 422 and "powodu" in r.json()["detail"]
    r = client.delete(f"/api/v1/employees/{emp}/pay-terms/{bad['id']}?reason=pomy%C5%82ka%20w%20kwocie", headers=o)
    assert r.status_code == 204
    rows = {p["id"]: p for p in client.get(f"/api/v1/employees/{emp}/pay-terms", headers=o).json()}
    assert rows[bad["id"]]["status"] == "cancelled" and rows[ok["id"]]["status"] == "active"
    assert rows[ok["id"]]["valid_to"] is None
    hist = client.get(f"/api/v1/employees/{emp}/history", headers=o).json()
    entry = next(h for h in hist if h["action"] == "cancel_pay")
    assert entry["detail"]["amount"] == "100.0000" and entry["detail"]["reason"] == "pomyłka w kwocie"
    # po anulowaniu można wpisać poprawną stawkę od tej samej daty
    assert _pay(client, o, emp, 35, str(TODAY - timedelta(days=3))).status_code == 201


def test_cannot_cancel_earlier_pay_before_later(client, s):
    o, emp = s["o"], s["emp"]
    first = _pay(client, o, emp, 30, "2026-01-05").json()
    _pay(client, o, emp, 40, str(TODAY - timedelta(days=3)))
    r = client.delete(f"/api/v1/employees/{emp}/pay-terms/{first['id']}?reason=test%20test", headers=o)
    assert r.status_code == 409


def test_pay_sanity_limit(client, s):  # B6/B10: stawka 1000 zł/h to prawie na pewno pomyłka (potwierdzenie w UI)
    r = _pay(client, s["o"], s["emp"], 99999, "2026-01-05")
    assert r.status_code == 422 and "nierealnie" in r.json()["detail"]


def _lock_month(client, o, month):
    from app.worktime.models import PeriodLock

    with SessionLocal() as db:
        db.add(PeriodLock(company_id=1, period_month=date.fromisoformat(month + "-01"),
                          locked_by=_uid("owner@firma.pl")))
        db.commit()


def test_month_lock_protects_pay_and_terms(client, s):  # B11
    o, emp = s["o"], s["emp"]
    assert _pay(client, o, emp, 30, "2026-01-05").status_code == 201
    _lock_month(client, o, "2026-10")
    r = _pay(client, o, emp, 100, "2026-10-26")
    assert r.status_code == 423 and "10.2026" in r.json()["detail"]
    r = client.post(f"/api/v1/employees/{emp}/terms", headers=o, json={
        "valid_from": "2026-10-20", "contract_type": "UOP"})
    assert r.status_code == 423
    r = client.post("/api/v1/employees", headers=o, json={
        "first_name": "A", "last_name": "B", "cooperation_start": "2026-10-05",
        "terms": {"valid_from": "2026-10-05", "contract_type": "UOP"}})
    assert r.status_code == 423
    # zmiana od następnego miesiąca nadal możliwa
    assert _pay(client, o, emp, 100, "2026-11-01").status_code == 201


# ---------------- zakończenie współpracy ----------------


def test_end_cooperation_blocked_by_approved_hours(client, s):  # B20
    r = _save(client, s["e"], [_day(d) for d in ("2026-11-23", "2026-11-24", "2026-11-25", "2026-11-26",
                                                  "2026-11-27")])
    client.post(f"/api/v1/me/timesheets/{WEEK}/submit", headers=s["e"], json={"version": r.json()["version"]})
    r = client.post(f"/api/v1/employees/{s['emp']}/end-cooperation", headers=s["o"],
                    json={"end_date": "2026-11-20", "reason": "koniec"})
    assert r.status_code == 409 and "godziny po 20.11.2026" in r.json()["detail"]
    r = client.post(f"/api/v1/employees/{s['emp']}/end-cooperation", headers=s["o"],
                    json={"end_date": "2026-11-30", "reason": "koniec"})
    assert r.status_code == 200


def test_end_cooperation_cannot_be_extended(client, s):  # U5
    ok = {"end_date": "2026-11-30", "reason": "koniec"}
    assert client.post(f"/api/v1/employees/{s['emp']}/end-cooperation", headers=s["o"], json=ok).status_code == 200
    r = client.post(f"/api/v1/employees/{s['emp']}/end-cooperation", headers=s["o"],
                    json={"end_date": "2026-12-31", "reason": "x"})
    assert r.status_code == 409 and "przedłużyć" in r.json()["detail"]


# ---------------- konta ----------------


def test_link_existing_account(client, owner):  # B8, B3 (dane)
    emp = client.post("/api/v1/employees", headers=owner, json={
        "first_name": "Jan", "last_name": "Czasowy", "email": "czas.jan@firma.pl", "cooperation_start": "2026-01-05",
        "terms": {"valid_from": "2026-01-05", "contract_type": "UOP"}}).json()["id"]
    with SessionLocal() as db:  # konto z Werkory bez kartoteki (powstało przy pierwszym wejściu)
        db.add(User(company_id=1, email="czas.jan@firma.pl", name="Jan", role="EMPLOYEE", password_hash="!werkora",
                    must_change_password=False))
        db.commit()
    r = client.post(f"/api/v1/employees/{emp}/account", headers=owner, json={"email": "czas.jan@firma.pl"})
    assert r.status_code == 409 and "Powiąż" in r.json()["detail"]
    r = client.post(f"/api/v1/employees/{emp}/link-account", headers=owner, json={"email": "czas.jan@firma.pl"})
    assert r.status_code == 200 and r.json()["user_id"]
    assert client.post(f"/api/v1/employees/{emp}/link-account", headers=owner,
                       json={"email": "czas.jan@firma.pl"}).status_code == 409
    assert client.post(f"/api/v1/employees/{emp}/link-account", headers=owner,
                       json={"email": "brak@firma.pl"}).status_code in (404, 409)


def test_auto_link_by_email_on_employee_create(client, owner):  # B8: konto istnieje przed kartoteką
    with SessionLocal() as db:
        db.add(User(company_id=1, email="nowy@firma.pl", name="Nowy", role="EMPLOYEE", password_hash="!werkora",
                    must_change_password=False))
        db.commit()
    r = client.post("/api/v1/employees", headers=owner, json={
        "first_name": "Nowy", "last_name": "Pracownik", "email": "nowy@firma.pl", "cooperation_start": "2026-01-05",
        "terms": {"valid_from": "2026-01-05", "contract_type": "UOP"}})
    assert r.status_code == 201 and r.json()["user_id"] is not None


def test_zero_week_unblocks(client, s):  # U3
    r = client.post("/api/v1/timesheets/zero", headers=s["o"], json={
        "employee_id": s["emp"], "week_start": "2026-11-23", "reason": "urlop bezpłatny"})
    assert r.status_code == 201 and r.json()["status"] == "approved" and r.json()["total_minutes"] == 0
    assert client.post("/api/v1/timesheets/zero", headers=s["o"], json={
        "employee_id": s["emp"], "week_start": "2026-11-23", "reason": "drugi raz"}).status_code == 409
    assert client.post("/api/v1/timesheets/zero", headers=s["e"], json={
        "employee_id": s["emp"], "week_start": "2026-11-30", "reason": "xxx"}).status_code == 403


# ---------------- organizacja, projekty, dokumenty, urlopy ----------------


def test_org_validation(client, owner):  # B23
    day = lambda i, w=True: {"day_index": i, "is_working": w, "start_time": "08:00" if w else None,  # noqa: E731
                             "end_time": "16:00" if w else None, "break_min": 0}
    body = {"name": "H", "daily_norm_min": 480, "days": [day(i, i < 5) for i in range(7)]}
    assert client.post("/api/v1/org/schedules", headers=owner, json=body).status_code == 201
    bad = {**body, "name": "H2", "daily_norm_min": 60}
    assert client.post("/api/v1/org/schedules", headers=owner, json=bad).status_code == 422
    same_days = [{**day(i), "end_time": "08:00"} for i in range(5)] + [day(5, False), day(6, False)]
    same = {**body, "name": "H3", "days": same_days}
    assert client.post("/api/v1/org/schedules", headers=owner, json=same).status_code == 422
    none = {**body, "name": "H4", "days": [day(i, False) for i in range(7)]}
    assert client.post("/api/v1/org/schedules", headers=owner, json=none).status_code == 422
    r = client.post("/api/v1/org/teams", headers=owner, json={"name": "Brygada A"})
    assert r.status_code == 201
    r = client.post("/api/v1/org/teams", headers=owner, json={"name": "  brygada a "})
    assert r.status_code == 409 and "już istnieje" in r.json()["detail"]
    tid = client.get("/api/v1/org/teams", headers=owner).json()[0]["id"]
    assert client.delete(f"/api/v1/org/teams/{tid}", headers=owner).status_code == 204
    assert client.get("/api/v1/org/teams", headers=owner).json() == []


def test_project_members_hours_hidden_from_employee(client, s):  # D5
    p = client.post("/api/v1/projects", headers=s["o"], json={"name": "Budowa"}).json()
    other = _employee(client, s["o"], first="Inny")
    client.post(f"/api/v1/projects/{p['id']}/members", headers=s["o"], json={"employee_id": s["emp"]})
    client.post(f"/api/v1/projects/{p['id']}/members", headers=s["o"], json={"employee_id": other})
    d = client.get(f"/api/v1/projects/{p['id']}", headers=s["e"]).json()
    mine = {m["employee_id"]: m["minutes"] for m in d["members"]}
    assert mine[s["emp"]] == 0 and mine[other] is None
    d = client.get(f"/api/v1/projects/{p['id']}", headers=s["o"]).json()
    assert all(m["minutes"] == 0 for m in d["members"])


def test_document_validation_message_polish(client, s):  # B19
    r = client.post(f"/api/v1/employees/{s['emp']}/documents", headers=s["o"], data={
        "category": "medical", "title": "Badania", "issued_on": "2026-05-02", "valid_until": "2026-05-01"})
    assert r.status_code == 422 and "Data ważności" in r.json()["detail"] and "pydantic" not in r.json()["detail"]


def test_leave_horizon_and_l4_preview(client, s):  # B14, B15, B12
    types = {t["code"]: t for t in client.get("/api/v1/leave/types", headers=s["e"]).json()}
    far = TODAY + timedelta(days=365 * 5)
    body = {"leave_type_id": types["WYPOCZYNKOWY"]["id"], "date_from": str(far), "date_to": str(far)}
    r = client.post("/api/v1/me/leave/requests", headers=s["e"], json=body)
    assert r.status_code == 422 and "w przyszłość" in r.json()["detail"]
    sick = next(t for t in types.values() if t["staff_only"])
    r = client.post("/api/v1/me/leave/requests/preview", headers=s["e"], json={
        "leave_type_id": sick["id"], "date_from": "2026-11-23", "date_to": "2026-11-23"})
    assert r.status_code == 403


def test_costs_export_csv_and_headers(client, s):  # D1
    r = client.get("/api/v1/costs/2026-11/export?format=csv", headers=s["o"])
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    r = client.get("/api/v1/costs/2026-11/export", headers=s["o"])
    assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"]


# ---------------- Werkora: powiązanie po e-mailu, ostatnie logowanie, zakończona współpraca ----------------


def test_platform_login_links_employee_by_email_and_sets_last_login(client, owner):  # B8, B9
    import dataclasses

    from app.identity import platform as pf
    from tests.test_werkora_platform import body

    emp = client.post("/api/v1/employees", headers=owner, json={
        "first_name": "Jan", "last_name": "Czasowy", "email": "czas.jan@firma.pl", "cooperation_start": "2026-01-05",
        "terms": {"valid_from": "2026-01-05", "contract_type": "UOP"}}).json()["id"]
    on = dataclasses.replace(pf.settings, platform_url="http://platforma.test", platform_tenant_id="")
    pf.settings, old = on, pf.settings
    old_fetch = pf.fetch_me
    pf._cache.clear()
    try:
        pf.fetch_me = lambda n, v: (200, body(uid=404, email="czas.jan@firma.pl", name="Jan", firm_role="member",
                                              time_role="employee", tenant=_tenant_of_company()))
        client.cookies.clear()
        client.cookies.set("wyceny_session", "s1")
        client.cookies.set("wyceny_csrf", "c1")
        r = client.get("/api/v1/me")
        assert r.status_code == 200, r.text
        assert r.json()["employee_id"] == emp and r.json()["last_login_at"] is not None
    finally:
        pf.settings, pf.fetch_me = old, old_fetch
        pf._cache.clear()


def _tenant_of_company():
    import uuid

    from app.org.models import Company

    with SessionLocal() as db:
        c = db.get(Company, 1)
        if c.tenant_id is None:
            c.tenant_id = uuid.UUID("7b0c1f4e-8a52-4c3e-9d1a-2f3e4d5c6b7a")
            db.commit()
        return str(c.tenant_id)


def test_inactive_account_reminder(client, s):  # R2 14
    with SessionLocal() as db:
        db.query(User).filter_by(email="employee@firma.pl").one().active = False
        db.commit()
    r = client.get("/api/v1/me/reminders", headers=s["o"])
    assert r.status_code == 200
    assert any(x["kind"] == "inactive_accounts" for x in r.json()), r.json()
