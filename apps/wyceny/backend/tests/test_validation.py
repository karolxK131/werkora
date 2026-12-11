"""Ujednolicona walidacja zakresów (E1-12, M-04, H-07)."""

import pytest
from sqlalchemy import select

from app.models import Project


@pytest.fixture()
def pid(db):
    return db.scalar(select(Project.id).where(Project.is_demo.is_(True)))


@pytest.mark.parametrize("body", [
    {"level_factors": {"standard": "-1"}},
    {"level_factors": {"standard": "0"}},
    {"condition_factors": {"wysokosc": "11"}},
    {"surcharges": [{"code": "R", "name": "Rabat", "pct": "-150", "base": ["M"]}]},
    {"surcharges": [{"code": "N", "name": "N", "pct": "5000", "base": ["M"]}]},
    {"lump_sum_net": "1e15"},
    {"area_m2": "-5"},
    {"deadline_days": "999999"},
])
def test_project_out_of_range_rejected(client, auth, pid, body):
    r = client.patch(f"/api/projects/{pid}", headers=auth, json=body)
    assert r.status_code == 422, (body, r.text)


def test_valid_discount_still_accepted(client, auth, pid):
    before = client.get(f"/api/projects/{pid}", headers=auth).json()["surcharges"]
    s = before + [{"code": "RB", "name": "Rabat", "pct": "-5", "base": ["M"], "kind": "profit"}]
    assert client.patch(f"/api/projects/{pid}", headers=auth, json={"surcharges": s}).status_code == 200
    assert client.patch(f"/api/projects/{pid}", headers=auth, json={"surcharges": before}).status_code == 200


@pytest.mark.parametrize("body", [
    {"source_type": "manual", "name": "x", "unit": "szt", "quantity": "1e15"},
    {"source_type": "manual", "name": "x", "unit": "szt", "quantity": "1", "unit_cost": "1e12"},
    {"source_type": "manual", "name": "x", "unit": "szt", "quantity_formula": "99999999999*10"},
    {"source_type": "manual", "name": "x", "unit": "szt", "quantity_formula": "1e308*1e308"},
    {"source_type": "manual", "name": "x", "unit": "szt", "quantity_formula": "(" * 240 + "1" + ")" * 240},
    {"source_type": "manual", "name": "x", "unit": "szt", "quantity_formula": "1+" * 300 + "1"},
])
def test_item_out_of_range_rejected(client, auth, pid, body):
    p = client.get(f"/api/projects/{pid}", headers=auth).json()
    sid = p["sections"][0]["id"]
    r = client.post(f"/api/projects/{pid}/items", headers=auth, json={"section_id": sid, **body})
    assert r.status_code == 422, (body, r.status_code, r.text[:200])


def test_material_price_range(client, auth):
    m = client.get("/api/materials?limit=1", headers=auth).json()
    mid = (m["items"] if isinstance(m, dict) else m)[0]["id"]
    s = client.get("/api/suppliers", headers=auth).json()[0]["id"]
    r = client.post(f"/api/materials/{mid}/prices", headers=auth,
                    json={"supplier_id": s, "currency": "PLN", "purchase_price": "1e11"})
    assert r.status_code == 422


def test_manual_item_in_range_accepted(client, auth, pid):
    p = client.get(f"/api/projects/{pid}", headers=auth).json()
    sid = p["sections"][0]["id"]
    r = client.post(f"/api/projects/{pid}/items", headers=auth,
                    json={"section_id": sid, "source_type": "manual", "name": "x", "unit": "szt",
                          "quantity_formula": "2*3,5+4", "unit_cost": "10"})
    assert r.status_code == 200, r.text
    item = next(i for s in r.json()["sections"] for i in s["items"] if i["name"] == "x") \
        if "sections" in r.json() else r.json()
    assert client.delete(f"/api/items/{item['id']}", headers=auth).status_code == 200
