"""Ostrzeżenia o brakach cen sprzętu i robocizny, blokada oferty (E1-14, M-02)."""

from decimal import Decimal as D

from sqlalchemy import select

from app import engine as E
from app.models import ItemComponent, Project


def test_engine_warns_about_missing_equipment_price():
    item = E.ItemInput(id="1", name="Montaż", unit="szt", quantity=D("2"),
                       equipment=[E.EquipmentLine("Podnośnik", "h", D("1"), D("0"), price_missing=True)])
    r = E.calculate_estimate(E.EstimateInput(sections=[E.SectionInput("s", "Sekcja", [item])]))
    assert any("Brak ceny sprzętu 'Podnośnik'" in w for w in r.warnings)
    assert r.sections[0].items[0].lines[0].price_missing is True


def test_offer_blocked_until_missing_prices_accepted(client, auth, db):
    demo = db.scalar(select(Project.id).where(Project.is_demo.is_(True)))
    r = client.post(f"/api/projects/{demo}/duplicate", headers=auth, json={"name": "Braki cen"})
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    p = db.get(Project, pid)
    comp = next(c for s in p.sections for it in s.items for c in it.components if c.kind == "material")
    comp.price_missing = True
    comp.unit_cost = D("0")
    lab = next(c for s in p.sections for it in s.items for c in it.components if c.kind == "labor")
    lab.unit_cost = D("0")
    db.commit()

    r = client.post(f"/api/projects/{pid}/offers", headers=auth, json={"kind": "simple"})
    assert r.status_code == 422
    msg = r.json()["detail"]
    assert "Brakuje cen w 2 miejscach" in msg and "materiał" in msg and "stawka robocizny" in msg
    r = client.post(f"/api/projects/{pid}/offers", headers=auth, json={"kind": "simple", "accept_missing_prices": True})
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
    log = client.get("/api/admin/audit?limit=5", headers=auth).json()
    assert any(a["action"] == "create_offer" and a["detail"].get("missing_prices") == 2 for a in log)
