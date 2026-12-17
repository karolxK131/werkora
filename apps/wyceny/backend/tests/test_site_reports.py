"""Raporty z budowy: pracownik wysyła materiał i godziny z telefonu, szef widzi koszt zlecenia i drukuje protokół."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select

from app.db import SessionLocal
from app.permissions import FORBIDDEN_KEYS
from app.tenancy import use_tenant
from tests.conftest import TENANT, make_user


def _keys(o):
    if isinstance(o, dict):
        for k, v in o.items():
            yield k
            yield from _keys(v)
    elif isinstance(o, list):
        for v in o:
            yield from _keys(v)


def _priced_material(client, auth):
    """Materiał z biblioteki z ceną zakupu (dane demo)."""
    from app.models import Material
    from app.services.catalog import current_prices

    with SessionLocal() as db, use_tenant(db, TENANT["id"]):
        for m in db.scalars(select(Material).order_by(Material.id)):
            prices = [p for p in current_prices(db, m.id, "PLN") if p.supplier.active]
            if prices:
                return m.id, min(p.purchase_price for p in prices), m.name
    raise AssertionError("brak materiału z ceną")


def _site(client, h):
    form = client.get("/api/site-reports/form", headers=h).json()
    return form["sites"][0]["id"], form


def test_worker_sends_report_without_seeing_costs_and_boss_sees_project_cost(client, auth):
    worker = make_user(client, auth, "monter-raport@example.com", "viewer")  # rola „pracownik” (employee)
    pid, form = _site(client, worker)
    assert form["workers"] and form["me"]["name"]
    assert not FORBIDDEN_KEYS & set(_keys(form))
    mid, unit_cost, mname = _priced_material(client, auth)
    trade = form["trades"][0]
    r = client.post("/api/site-reports", headers=worker, json={
        "project_id": pid, "note": "Rozprowadzone przewody w kuchni",
        "materials": [{"material_id": mid, "quantity": "10"}, {"name": "Kołki 6 mm", "unit": "opak", "quantity": 2}],
        "labor": [{"user_id": form["me"]["id"], "hours": "8", "trade_name": trade},
                  {"worker_name": "Jan Pomocnik", "hours": "6.5"}],
    })
    assert r.status_code == 200, r.text
    rid = r.json()["id"]

    mine = client.get("/api/site-reports/mine", headers=worker).json()
    assert mine[0]["id"] == rid and mine[0]["labor_hours"] == "14.5000"
    assert not FORBIDDEN_KEYS & set(_keys(mine)), "pracownik nie widzi kosztów"
    for url in ("/api/site-reports", "/api/site-reports/summary", f"/api/projects/{pid}/site-costs"):
        assert client.get(url, headers=worker).status_code == 403, url
    assert client.post(f"/api/projects/{pid}/site-protocol", headers=worker, json={}).status_code == 403
    assert client.delete(f"/api/site-reports/{rid}", headers=worker).status_code == 403

    full = next(x for x in client.get(f"/api/site-reports?project_id={pid}", headers=auth).json()["items"] if x["id"] == rid)
    assert Decimal(full["material_cost"]) == (unit_cost * 10).quantize(Decimal("0.01"))
    assert full["materials"][1]["price_missing"] is True  # spoza biblioteki – bez ceny
    assert full["labor"][0]["worker_name"] == form["me"]["name"] and full["labor"][0]["trade_name"] == trade
    assert full["labor"][1]["trade_name"], "bez wybranego rodzaju pracy – domyślny ze stawką"
    assert Decimal(full["labor_cost"]) > 0
    assert Decimal(full["total_cost"]) == Decimal(full["material_cost"]) + Decimal(full["labor_cost"])

    cost = client.get(f"/api/projects/{pid}/site-costs", headers=auth).json()
    # koszt zlecenia = materiał z raportów + praca z kart Czasu (D-W7); bez kart robocizna z raportów nie liczy się
    assert cost["reports"] >= 1 and Decimal(cost["material_cost"]) >= Decimal(full["material_cost"])
    assert cost["labor_cost"] == "0.00" and cost["labor_source"] == "time"
    assert Decimal(cost["reported_hours"]) >= Decimal("14.5")
    summary = client.get("/api/site-reports/summary", headers=auth).json()
    assert any(s["project_id"] == pid for s in summary)

    # protokół dla klienta: PDF, bez kosztów zakupu
    r = client.post(f"/api/projects/{pid}/site-protocol", headers=auth,
                    json={"report_ids": [rid], "amount_net": "1500", "notes": "Odbiór bez zastrzeżeń"})
    assert r.status_code == 200, r.text
    assert r.content[:4] == b"%PDF" and r.headers["content-type"] == "application/pdf"

    # zmiana ceny materiału nie zmienia wysłanego raportu (kopia z chwili wysłania)
    from app.models import Material, MaterialPrice

    with SessionLocal() as db, use_tenant(db, TENANT["id"]):
        m = db.get(Material, mid)
        p = min((x for x in m.prices), key=lambda x: x.purchase_price)
        db.add(MaterialPrice(material_id=mid, supplier_id=p.supplier_id, currency="PLN", purchase_price=unit_cost * 3))
        db.commit()
    again = next(x for x in client.get("/api/site-reports", headers=auth).json()["items"] if x["id"] == rid)
    assert again["material_cost"] == full["material_cost"]

    assert client.delete(f"/api/site-reports/{rid}", headers=auth).status_code == 200
    assert all(x["id"] != rid for x in client.get("/api/site-reports", headers=auth).json()["items"])


def test_report_validation(client, auth):
    pid, form = _site(client, auth)
    post = lambda js: client.post("/api/site-reports", headers=auth, json=js)  # noqa: E731
    assert post({"project_id": pid}).status_code == 422  # pusty raport
    assert post({"project_id": pid, "labor": [{"worker_name": "A", "hours": 25}]}).status_code == 422
    assert post({"project_id": pid, "labor": [{"worker_name": " ", "hours": 2}]}).status_code == 422
    assert post({"project_id": pid, "materials": [{"name": "", "quantity": 1}]}).status_code == 422
    assert post({"project_id": pid, "materials": [{"name": "X", "quantity": 0}]}).status_code == 422
    future = (date.today() + timedelta(days=1)).isoformat()
    assert post({"project_id": pid, "report_date": future, "labor": [{"worker_name": "A", "hours": 1}]}).status_code == 422
    assert post({"project_id": 999999, "labor": [{"worker_name": "A", "hours": 1}]}).status_code == 404
    assert post({"project_id": pid, "labor": [{"user_id": 999999, "hours": 1}]}).status_code == 404
    assert post({"project_id": pid, "materials": [{"material_id": 999999, "quantity": 1}]}).status_code == 404
    # protokół bez raportów w okresie
    r = client.post(f"/api/projects/{pid}/site-protocol", headers=auth, json={"date_from": "2001-01-01",
                                                                          "date_to": "2001-01-02"})
    assert r.status_code == 422


def test_closed_project_takes_no_reports(client, auth):
    p = client.post("/api/projects", headers=auth, json={"name": "Budowa odrzucona", "start": "empty"}).json()
    assert client.post(f"/api/projects/{p['id']}/status", headers=auth, json={"status": "rejected"}).status_code == 200
    sites = client.get("/api/site-reports/form", headers=auth).json()["sites"]
    assert all(s["id"] != p["id"] for s in sites)
    r = client.post("/api/site-reports", headers=auth, json={"project_id": p["id"],
                                                              "labor": [{"worker_name": "A", "hours": 1}]})
    assert r.status_code == 409


def test_plan_vs_actual_compares_estimate_with_site_reports(client, auth):
    from app.models import Project

    with SessionLocal() as db, use_tenant(db, TENANT["id"]):
        pid = db.scalars(select(Project).where(Project.total_net > 0, Project.deleted_at.is_(None))
                         .order_by(Project.id)).first().id
    full = client.get(f"/api/projects/{pid}", headers=auth).json()
    line = next(ln for s in full["calculation"]["sections"] for it in s["items"] for ln in it["lines"]
                if ln["kind"] == "material")
    comp = next(c for s in full["sections"] for it in s["items"] for c in it["components"]
                if c["kind"] == "material" and c["name"] == line["name"])
    r = client.post("/api/site-reports", headers=auth, json={
        "project_id": pid, "materials": [{"material_id": comp["material_id"], "quantity": "3"},
                                         {"name": "Taśma dodatkowa", "unit": "szt", "quantity": "1"}],
        "labor": [{"worker_name": "Ekipa A", "hours": "7"}]})
    assert r.status_code == 200, r.text
    pva = client.get(f"/api/projects/{pid}/plan-vs-actual", headers=auth).json()
    assert Decimal(pva["estimate"]["net"]) > 0 and Decimal(pva["estimate"]["material_cost"]) > 0
    assert pva["actual"]["labor_hours"] == "0.00" and Decimal(pva["actual"]["reported_hours"]) >= 7  # D-W7
    assert pva["actual"]["labor_message"] == "Brak zatwierdzonych kart czasu pracy dla tego zlecenia"
    assert any(w["name"] == "Ekipa A" for w in pva["reported_workers"])
    row = next(m for m in pva["materials"] if m["name"] == line["name"] and m["unit"] == line["unit"])
    assert Decimal(row["planned_qty"]) > 0 and Decimal(row["used_qty"]) >= 3 and not row["extra"]
    assert next(m for m in pva["materials"] if m["name"] == "Taśma dodatkowa")["extra"] is True
    assert pva["workers"] == []  # godziny pracowników – z kart Czasu pracy
    worker = make_user(client, auth, "monter-raport@example.com", "viewer")
    assert client.get(f"/api/projects/{pid}/plan-vs-actual", headers=worker).status_code == 403


# ---------------- poprawki z testu 15.12: idempotencja, granice, stronicowanie ----------------


def test_client_request_id_makes_resend_idempotent(client, auth):
    pid, _ = _site(client, auth)
    body = {"project_id": pid, "client_request_id": "abc12345-key", "labor": [{"worker_name": "Ekipa Idem", "hours": 3}]}
    a = client.post("/api/site-reports", headers=auth, json=body)
    b = client.post("/api/site-reports", headers=auth, json=body)
    assert a.status_code == b.status_code == 200
    assert a.json()["id"] == b.json()["id"] and b.json()["duplicate"] is True
    items = client.get(f"/api/site-reports?project_id={pid}&limit=200", headers=auth).json()["items"]
    assert sum(1 for x in items if x["id"] == a.json()["id"]) == 1
    # nagłówek Idempotency-Key działa tak samo
    h = {**auth, "Idempotency-Key": "header-key-0001"}
    c = client.post("/api/site-reports", headers=h, json={"project_id": pid, "labor": [{"worker_name": "Ekipa H", "hours": 2}]})
    d = client.post("/api/site-reports", headers=h, json={"project_id": pid, "labor": [{"worker_name": "Ekipa H", "hours": 2}]})
    assert c.json()["id"] == d.json()["id"]


def test_report_limits_dates_hours_and_quantity(client, auth):
    pid, _ = _site(client, auth)
    post = lambda js: client.post("/api/site-reports", headers=auth, json={"project_id": pid, **js})  # noqa: E731
    old = (date.today() - timedelta(days=800)).isoformat()
    r = post({"report_date": old, "labor": [{"worker_name": "X", "hours": 1}]})
    assert r.status_code == 422 and "odległa" in r.json()["detail"]
    assert post({"materials": [{"name": "Kabel", "quantity": "999999999"}]}).status_code == 422
    assert post({"labor": [{"worker_name": "X", "hours": "0.001"}]}).status_code == 422
    r = post({"labor": [{"worker_name": "Dwa Razy", "hours": 16}, {"worker_name": "dwa razy", "hours": 16}]})
    assert r.status_code == 422 and "24" in r.json()["detail"]
    ok = post({"report_date": (date.today() - timedelta(days=5)).isoformat(), "labor": [{"worker_name": "Dzień", "hours": 10}]})
    assert ok.status_code == 200


def test_total_hours_per_member_per_day_across_reports(client, auth):
    pid, form = _site(client, auth)
    me = form["me"]["id"]
    day = (date.today() - timedelta(days=30)).isoformat()
    post = lambda h: client.post("/api/site-reports", headers=auth, json={  # noqa: E731
        "project_id": pid, "report_date": day, "labor": [{"user_id": me, "hours": h}]})
    assert post(16).status_code == 200
    r = post(10)
    assert r.status_code == 422 and "24 h" in r.json()["detail"]
    assert post(8).status_code == 200


def test_new_project_report_returns_warning_and_form_lists_named_members(client, auth):
    _, form = _site(client, auth)
    assert all(w["name"].strip() for w in form["workers"])
    p = client.post("/api/projects", headers=auth, json={"name": "Wycena bez oferty", "start": "empty"}).json()
    assert p["status"] == "new"
    r = client.post("/api/site-reports", headers=auth, json={"project_id": p["id"], "labor": [{"worker_name": "N", "hours": 1}]})
    assert r.status_code == 200 and "warning" in r.json(), r.text


def test_reports_list_is_paginated_with_total(client, auth):
    pid, _ = _site(client, auth)
    for i in range(3):
        client.post("/api/site-reports", headers=auth, json={"project_id": pid, "labor": [{"worker_name": f"P{i}", "hours": 1}]})
    page = client.get(f"/api/site-reports?project_id={pid}&limit=2&offset=0", headers=auth).json()
    assert len(page["items"]) == 2 and page["total"] >= 3
    rest = client.get(f"/api/site-reports?project_id={pid}&limit=2&offset=2", headers=auth).json()
    assert rest["items"] and rest["items"][0]["id"] not in {x["id"] for x in page["items"]}


# ---------------- D-W7: godziny i koszt pracy z kart Czasu pracy ----------------

NO_CARDS = "Brak zatwierdzonych kart czasu pracy dla tego zlecenia"


def _fake_labor(approved="54.00", pending="5.00", cost="2111.00", months=("2026-11",)):
    def fake(db, tenant_id, pids):
        return {pid: {"available": True, "approved_hours": approved, "pending_hours": pending, "labor_cost": cost,
                      "employer_cost": cost, "cost_months": list(months), "cost_pending": not months,
                      "employees": [{"name": "Adam", "approved_hours": "40.00", "pending_hours": "5.00"},
                                    {"name": "Basia", "approved_hours": "14.00", "pending_hours": "0.00"}],
                      "projects": [{"id": 1, "name": "Czas"}], "message": None} for pid in pids}
    return fake


def test_labor_from_time_cards_drives_realization_costs_and_protocol(client, auth, monkeypatch):
    from app.routers import site_reports as sr

    pid, _ = _site(client, auth)
    r = client.post("/api/site-reports", headers=auth, json={
        "project_id": pid, "materials": [{"name": "Taśma D-W7", "unit": "szt", "quantity": "2"}],
        "labor": [{"worker_name": "Zgłoszony", "hours": "6"}]})
    assert r.status_code == 200, r.text
    # 1) brak kart (Czas niedostępny / bez zatwierdzonych): komunikat, nie 0 bez wyjaśnienia
    pva = client.get(f"/api/projects/{pid}/plan-vs-actual", headers=auth).json()
    assert pva["time"]["available"] is False and pva["time"]["message"] == NO_CARDS
    assert pva["actual"]["labor_message"] == NO_CARDS and pva["actual"]["labor_cost"] == "0.00"
    cost = client.get(f"/api/projects/{pid}/site-costs", headers=auth).json()
    assert cost["labor_message"] == NO_CARDS and Decimal(cost["reported_hours"]) >= 6
    pdf = client.post(f"/api/projects/{pid}/site-protocol", headers=auth, json={})
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    # 2) są zatwierdzone karty (54 h, koszt z zamkniętego miesiąca) i godziny oczekujące (5 h)
    monkeypatch.setattr(sr, "job_labor", _fake_labor())
    pva = client.get(f"/api/projects/{pid}/plan-vs-actual", headers=auth).json()
    a = pva["actual"]
    assert a["labor_hours"] == "54.00" and a["pending_hours"] == "5.00" and a["labor_cost"] == "2111.00"
    assert Decimal(a["cost_total"]) == Decimal(a["material_cost"]) + Decimal("2111.00")
    assert Decimal(a["reported_hours"]) >= 6 and a["labor_message"] is None
    assert [w["name"] for w in pva["workers"]] == ["Adam", "Basia"]
    cost = client.get(f"/api/projects/{pid}/site-costs", headers=auth).json()
    assert cost["labor_hours"] == "54.00" and cost["labor_cost"] == "2111.00" and cost["pending_hours"] == "5.00"
    assert Decimal(cost["total_cost"]) == Decimal(cost["material_cost"]) + Decimal("2111.00")
    summary = next(x for x in client.get("/api/site-reports/summary", headers=auth).json() if x["project_id"] == pid)
    assert summary["labor_cost"] == "2111.00" and summary["labor_hours"] == "54.00"
    pdf = client.post(f"/api/projects/{pid}/site-protocol", headers=auth, json={})
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    # 3) zatwierdzone godziny, ale żaden miesiąc jeszcze nie zamknięty: godziny są, koszt „po zamknięciu”
    monkeypatch.setattr(sr, "job_labor", _fake_labor(cost="0.00", months=()))
    cost = client.get(f"/api/projects/{pid}/site-costs", headers=auth).json()
    assert cost["labor_hours"] == "54.00" and cost["labor_cost"] == "0.00" and cost["labor_cost_pending"] is True
    assert "zamknięciu miesiąca" in cost["labor_message"]


def test_job_labor_without_shared_db_gives_message(client, auth, db):
    from app.routers.werkora_time import job_labor

    pid = client.post("/api/projects", headers=auth, json={"name": "Bez Czasu", "start": "empty"}).json()["id"]
    out = job_labor(db, TENANT["id"], [pid])[pid]
    if db.get_bind().dialect.name != "postgresql":
        assert out["available"] is False
    assert out["approved_hours"] == "0.00" and out["message"] == NO_CARDS
    body = client.get(f"/api/projects/{pid}/time-hours", headers=auth).json()
    assert body["message"] == NO_CARDS and body["pending_hours"] == "0.00"
