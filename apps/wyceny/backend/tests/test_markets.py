"""Rynek DE i waluta EUR wyłączone flagą (E1-07, D-02 a) oraz dashboard w jednej walucie (H-03)."""

from decimal import Decimal as D

from sqlalchemy import select

from app.models import LaborTrade, Market, Project


def test_default_only_pl(client, auth, db):
    assert [m["code"] for m in client.get("/api/markets", headers=auth).json()] == ["PL"]
    cfg = client.get("/api/app-config", headers=auth).json()
    assert cfg == {"enabled_markets": ["PL"], "currencies": ["PLN"], "offer_languages": ["pl"],
                   "report_currency": "PLN"}
    # dane DE zostają w bazie
    assert db.get(Market, "DE") is not None
    assert db.scalar(select(LaborTrade).where(LaborTrade.market == "DE")) is not None
    assert all(t["market"] == "PL" for t in client.get("/api/labor-trades", headers=auth).json())


def test_disabled_market_rejected(client, auth):
    r = client.post("/api/projects", headers=auth, json={"name": "DE", "country": "DE"})
    assert r.status_code == 422 and "wyłączony" in r.json()["detail"]
    assert client.post("/api/labor-trades", headers=auth, json={"name": "X", "market": "DE", "currency": "EUR",
                                                               "hourly_rate": "50"}).status_code == 422
    assert client.post("/api/suppliers", headers=auth, json={"name": "Lieferant", "country": "DE",
                                                            "currency": "EUR"}).status_code == 422
    assert client.get("/api/assemblies/1/preview?country=DE&currency=EUR", headers=auth).status_code == 422


def test_dashboard_never_mixes_currencies(client, auth, db, de_enabled):
    before = client.get("/api/dashboard", headers=auth).json()
    r = client.post("/api/projects", headers=auth, json={"name": "Projekt EUR do dashboardu", "country": "DE"})
    assert r.status_code == 200
    p = db.get(Project, r.json()["id"])
    p.total_net = D("1000000")
    p.status = "accepted"
    db.commit()
    after = client.get("/api/dashboard", headers=auth).json()
    assert after["currency"] == "PLN" and after["currencies"] == ["PLN"]
    assert after["offers_value"] == before["offers_value"] and after["accepted_value"] == before["accepted_value"]
    assert after["excluded_other_currency"] == before["excluded_other_currency"] + 1
    p.deleted_at = p.updated_at
    db.commit()


def test_existing_de_project_still_readable_when_disabled(client, auth, db, monkeypatch):
    pid = db.scalar(select(Project.id).where(Project.country == "DE"))
    assert pid, "projekt DE z innych testów"
    r = client.get(f"/api/projects/{pid}", headers=auth)
    assert r.status_code == 200 and r.json()["currency"] == "EUR"
    assert client.post(f"/api/projects/{pid}/duplicate", headers=auth, json={}).status_code == 422
    assert client.post(f"/api/projects/{pid}/offers", headers=auth, json={"kind": "simple"}).status_code == 422
