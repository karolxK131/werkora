"""Werkora (faza 4b): materiały z Projektowania jako pozycje wyceny; godziny z Czasu poza wspólną bazą."""

from sqlalchemy import func, select

from app.models import Material
from tests.conftest import make_user


def _project(client, auth):
    r = client.post("/api/projects", headers=auth, json={"name": "Plan z Projektowania", "start": "empty"})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_plan_materials_become_items(client, auth, db):
    mat = db.scalar(select(Material).where(Material.archived.is_(False)).order_by(Material.id).limit(1))
    pid = _project(client, auth)
    body = {"plan_name": "Dom parter", "lines": [
        {"group": "osprzęt", "name": mat.name.upper(), "unit": mat.unit, "quantity": "12"},
        {"group": "przewody", "name": "Przewód XYZ 3x9", "unit": "m", "quantity": "137", "note": "naddatek 5%"},
        {"group": "przewody", "name": "Bez skali", "unit": "m", "quantity": None},
    ]}
    r = client.post(f"/api/projects/{pid}/plan-import", headers=auth, json=body)
    assert r.status_code == 200, r.text
    out = r.json()
    assert (out["matched"], out["manual"], out["skipped"]) == (1, 1, 1)
    sec = next(s for s in out["project"]["sections"] if s["id"] == out["section_id"])
    assert sec["name"] == "Projektowanie: Dom parter"
    items = {i["name"]: i for i in sec["items"]}
    assert items[mat.name]["source_type"] == "material" and items[mat.name]["quantity"] in ("12", "12.000", "12.0000")
    manual = items["Przewód XYZ 3x9"]
    assert manual["source_type"] == "manual" and manual["unit"] == "m"
    assert manual["notes"] == "Z Projektowania – przewody – naddatek 5%"
    # ponowne wysłanie dodaje drugą sekcję
    again = client.post(f"/api/projects/{pid}/plan-import", headers=auth, json=body).json()
    assert again["section_id"] != out["section_id"]


def test_plan_name_matches_library_by_unique_prefix(db):
    from app.routers.werkora_plan import find_material

    mat = db.scalar(select(Material).where(Material.archived.is_(False), func.length(Material.name) > 14).order_by(Material.id).limit(1))
    prefix = mat.name[:12]
    found = find_material(db, prefix)
    n = db.scalar(select(func.count()).select_from(Material).where(func.lower(Material.name).like(prefix.lower() + "%"),
                                                                    Material.archived.is_(False)))
    # jednoznaczny początek nazwy → ten materiał; kilka wariantów → brak dopasowania (pozycja ręczna)
    assert (found is not None and found.id == mat.id) if n == 1 else found is None
    assert find_material(db, "Zupełnie nieistniejący materiał") is None


def test_plan_import_needs_edit_rights_and_lines(client, auth):
    pid = _project(client, auth)
    assert client.post(f"/api/projects/{pid}/plan-import", headers=auth,
                       json={"plan_name": "X", "lines": []}).status_code == 422
    h = make_user(client, auth, "monter-plan@example.com", "viewer")
    r = client.post(f"/api/projects/{pid}/plan-import", headers=h,
                    json={"plan_name": "X", "lines": [{"name": "A", "quantity": "1"}]})
    assert r.status_code == 403


def test_time_hours_unavailable_outside_shared_db(client, auth, db):
    pid = _project(client, auth)
    r = client.get(f"/api/projects/{pid}/time-hours", headers=auth)
    assert r.status_code == 200, r.text
    body = r.json()
    if db.get_bind().dialect.name != "postgresql":
        assert body["available"] is False
    assert body["approved_hours"] == "0.00" and body["employees"] == []
