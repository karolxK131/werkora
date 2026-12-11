"""Koszty pracy: raport (tylko szef), kurs wg polityki, zamrożenie przy blokadzie, brak kursu (C-04…C-07)."""

from datetime import date
from decimal import Decimal

import pytest

from app.core.db import SessionLocal
from app.currency.models import ExchangeRate
from app.currency.rates import rate_for
from tests.conftest import role_headers
from tests.test_periods import MONTH, START, W1, W2, _approve_week, _link, _uid


def _nbp(day: str, rate: str, currency="EUR", no="210/A/NBP/2026"):
    with SessionLocal() as db:
        db.add(ExchangeRate(source="NBP", nbp_table="A", table_no=no, currency=currency, rate_type="mid",
                            effective_date=date.fromisoformat(day), rate=Decimal(rate)))
        db.commit()


@pytest.fixture
def s(client, owner):
    r = client.post("/api/v1/employees", headers=owner, json={
        "first_name": "Jan", "last_name": "Kowalski", "cooperation_start": START,
        "terms": {"valid_from": START, "contract_type": "UOP", "manager_user_id": _uid("manager@firma.pl")}})
    emp = r.json()["id"]
    _link("employee@firma.pl", emp)
    r = client.post(f"/api/v1/employees/{emp}/pay-terms", headers=owner, json={
        "pay_kind": "hourly", "amount": "22", "currency": "EUR", "valid_from": START, "employer_cost_factor": "1.2"})
    assert r.status_code == 201, r.text
    s = {"emp": emp, "e": role_headers(client, "EMPLOYEE"), "m": role_headers(client, "MANAGER"), "o": owner,
         "adm": role_headers(client, "ADMIN")}
    _approve_week(client, s, W1)
    _approve_week(client, s, W2)
    return s


def test_c01_report_provisional_with_fx(client, s):
    _nbp("2026-10-30", "4.25")
    rep = client.get(f"/api/v1/costs/{MONTH}", headers=s["o"]).json()
    assert rep["status"] == "provisional" and rep["estimated"] is False and rep["missing_rates"] == []
    assert rep["totals"]["by_currency"] == {"EUR": "1760.00"}           # 80 h × 22 EUR
    assert rep["totals"]["amount_pln"] == "7480.00"
    assert rep["totals"]["employer_cost_pln"] == "8976.00"
    assert rep["fx"] == [{"currency": "EUR", "rate": "4.250000", "effective_date": "2026-10-30",
                          "table_no": "210/A/NBP/2026", "source": "NBP"}]
    [emp] = rep["by_employee"]
    assert emp["name"] == "Jan Kowalski" and emp["minutes"] == 80 * 60
    assert rep["by_project"][0]["name"] == "bez projektu"


def test_only_owner_sees_costs(client, s):
    for role in ("ADMIN", "MANAGER", "ACCOUNTANT", "EMPLOYEE"):
        assert client.get(f"/api/v1/costs/{MONTH}", headers=role_headers(client, role)).status_code == 403


def test_c05_frozen_cost_ignores_new_rate(client, s):
    _nbp("2026-10-29", "4.25")
    assert client.post(f"/api/v1/periods/{MONTH}/lock", headers=s["adm"]).status_code == 200
    _nbp("2026-10-30", "5.00", no="211/A/NBP/2026")  # kurs pobrany po zamrożeniu
    rep = client.get(f"/api/v1/costs/{MONTH}", headers=s["o"]).json()
    assert rep["status"] == "frozen" and rep["totals"]["amount_pln"] == "7480.00"
    r = client.post(f"/api/v1/periods/{MONTH}/unlock", headers=s["adm"], json={"reason": "nowy kurs"})
    assert r.status_code == 200
    assert client.get(f"/api/v1/costs/{MONTH}", headers=s["o"]).json()["totals"]["amount_pln"] == "8800.00"
    assert client.post(f"/api/v1/periods/{MONTH}/lock", headers=s["adm"]).status_code == 200
    rep = client.get(f"/api/v1/costs/{MONTH}", headers=s["o"]).json()
    assert rep["status"] == "frozen" and rep["fx"][0]["table_no"] == "211/A/NBP/2026"


def test_c07_missing_rate_blocks_lock_until_manual_rate(client, s):
    st = client.get(f"/api/v1/periods/{MONTH}", headers=s["adm"]).json()
    assert st["missing_rates"] == ["EUR"] and st["can_lock"] is False
    r = client.post(f"/api/v1/periods/{MONTH}/lock", headers=s["adm"])
    assert r.status_code == 409 and "EUR" in r.json()["detail"]
    rep = client.get(f"/api/v1/costs/{MONTH}", headers=s["o"]).json()
    assert rep["missing_rates"] == ["EUR"] and rep["by_employee"][0]["missing_rate"] is True
    assert client.post("/api/v1/currency/rates/fetch", headers=s["adm"],
                       json={"date_from": "2026-10-01", "date_to": "2026-10-31"}).status_code == 502
    r = client.post("/api/v1/currency/rates/manual", headers=s["adm"],
                    json={"currency": "EUR", "effective_date": "2026-10-31", "rate": "4.3", "note": "awaria NBP"})
    assert r.status_code == 201, r.text
    assert client.post("/api/v1/currency/rates/manual", headers=s["m"],
                       json={"currency": "EUR", "effective_date": "2026-10-31", "rate": "4.3"}).status_code == 403
    assert client.post(f"/api/v1/periods/{MONTH}/lock", headers=s["adm"]).status_code == 200
    rep = client.get(f"/api/v1/costs/{MONTH}", headers=s["o"]).json()
    assert rep["fx"][0]["source"] == "MANUAL" and rep["totals"]["amount_pln"] == "7568.00"


def test_rates_listing_and_export(client, s):
    _nbp("2026-10-30", "4.25")
    rates = client.get("/api/v1/currency/rates?currency=EUR&date_from=2026-10-01&date_to=2026-10-31",
                       headers=s["e"]).json()
    assert [r["table_no"] for r in rates] == ["210/A/NBP/2026"]
    x = client.get(f"/api/v1/costs/{MONTH}/export", headers=s["o"])
    assert x.status_code == 200 and x.content[:2] == b"PK"


def test_c04_rate_from_last_table_before_month_end(client):
    _nbp("2027-01-29", "4.10", no="020/A/NBP/2027")
    _nbp("2027-02-01", "4.20", no="021/A/NBP/2027")
    with SessionLocal() as db:
        r = rate_for(db, 1, "EUR", date(2027, 1, 31), fetch=False)
        assert r.effective_date == date(2027, 1, 29) and r.table_no == "020/A/NBP/2027"
        assert rate_for(db, 1, "PLN", date(2027, 1, 31)).rate == 1
        assert rate_for(db, 1, "USD", date(2027, 1, 31), fetch=False) is None
