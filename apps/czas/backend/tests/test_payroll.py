"""Eksport do płac (PL1–PL6): godziny, nieobecności wg rodzaju, stawki tylko dla szefa, CSV dla polskiego Excela."""

import io

import pytest
from openpyxl import load_workbook

from app.core.audit import AuditLog
from app.core.db import SessionLocal
from tests.test_periods import MONTH, W1, W2, _approve_week, _days, s  # noqa: F401  (fixture s)

URL = f"/api/v1/periods/{MONTH}/payroll-export"


def _types(client, h):
    return {t["code"]: t["id"] for t in client.get("/api/v1/leave/types", headers=h).json()}


@pytest.fixture
def ready(client, s):  # noqa: F811
    r = client.post(f"/api/v1/employees/{s['emp']}/pay-terms", headers=s["o"], json={
        "pay_kind": "monthly", "amount": "6500", "currency": "PLN", "valid_from": W1})
    assert r.status_code == 201, r.text
    # L4 w poniedziałek i wtorek 26–27.10, praca środa–piątek
    r = client.post("/api/v1/leave/requests", headers=s["a"], json={
        "employee_id": s["emp"], "leave_type_id": _types(client, s["e"])["CHOROBA"],
        "date_from": W2, "date_to": "2026-10-27"})
    assert r.status_code == 201, r.text
    _approve_week(client, s, W1, days=_days(W1, end="17:00"))       # 5 × 2 h ponad normę
    version = client.get(f"/api/v1/me/timesheets/{W2}", headers=s["e"]).json()["version"]
    d2 = _days(W2)[2:]
    r = client.put(f"/api/v1/me/timesheets/{W2}", headers=s["e"], json={"version": version, "days": d2})
    assert r.status_code == 200, r.text
    r = client.post(f"/api/v1/me/timesheets/{W2}/submit", headers=s["e"], json={"version": r.json()["version"]})
    ts = r.json()
    r = client.post(f"/api/v1/timesheets/{ts['id']}/approve", headers=s["m"], json={"version": ts["version"]})
    assert r.status_code == 200, r.text
    assert client.post(f"/api/v1/periods/{MONTH}/lock", headers=s["adm"]).status_code == 200
    return s


def _sheet(content):
    ws = load_workbook(io.BytesIO(content)).active
    rows = [[c.value for c in r] for r in ws.iter_rows()]
    i = next(i for i, r in enumerate(rows) if r[0] == "Nr ewid.")
    return rows[:i], rows[i], rows[i + 1:]


def test_xlsx_hours_and_absences(client, ready):
    r = client.get(URL, headers=ready["a"])
    assert r.status_code == 200 and r.content[:2] == b"PK"
    assert 'filename="place_2026-10.xlsx"' in r.headers["content-disposition"]
    notes, head, rows = _sheet(r.content)
    assert "Choroba (L4) [dni]" in head and "Choroba (L4) [h]" in head
    assert "Wynagrodzenie zasadnicze" not in head                     # księgowa nie widzi stawek (D-06)
    [row] = rows
    v = dict(zip(head, row, strict=True))
    assert v["Nazwisko"] == "Kowalski" and v["Forma"] == "umowa o pracę"
    assert v["Dni pracy"] == 8 and v["Przepracowane [h]"] == 74.0
    assert v["Nadgodziny 50% [h]"] == 10.0 and v["Choroba (L4) [dni]"] == 2 and v["Choroba (L4) [h]"] == 16.0
    assert any("niepotwierdzone ewidencje: 1" in (n[0] or "") for n in notes)
    assert not any("nie jest zablokowany" in (n[0] or "") for n in notes)


def test_owner_sees_pay_and_export_is_audited(client, ready):
    r = client.get(URL, headers=ready["o"])
    _, head, [row] = _sheet(r.content)
    v = dict(zip(head, row, strict=True))
    assert v["Wynagrodzenie zasadnicze"] == 6500.0 and v["Rodzaj stawki"] == "miesięczna" and v["Waluta"] == "PLN"
    with SessionLocal() as db:
        log = db.query(AuditLog).filter_by(action="payroll.export").one()
        assert log.detail["with_pay"] is True and log.detail["month"] == MONTH


def test_csv_for_polish_excel(client, ready):
    r = client.get(URL + "?format=csv", headers=ready["a"])
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    text = r.content.decode("utf-8")
    assert text.startswith("﻿Nr ewid.;Nazwisko;Imię;")
    line = text.splitlines()[1].split(";")
    assert line[1:3] == ["Kowalski", "Jan"] and "74,00" in line


def test_unlocked_month_is_flagged(client, s):  # noqa: F811
    notes, _, rows = _sheet(client.get(URL, headers=s["a"]).content)
    assert rows == []
    assert any("nie jest zablokowany" in (n[0] or "") for n in notes)


def test_permissions(client, ready):
    assert client.get(URL, headers=ready["m"]).status_code == 403
    assert client.get(URL, headers=ready["e"]).status_code == 403
    assert client.get(URL + "?format=pdf", headers=ready["a"]).status_code == 422
