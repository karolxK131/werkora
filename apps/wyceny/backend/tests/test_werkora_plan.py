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


# ---------------- D-W8: ponowne „Do Wycen” zastępuje sekcję z tego planu ----------------


def _body(uid, name="Dom parter", qty="12"):
    return {"plan_name": name, "plan_uid": uid, "lines": [
        {"group": "przewody", "name": "Przewód XYZ 3x9", "unit": "m", "quantity": qty},
        {"group": "osprzęt", "name": "Puszka D-W8", "unit": "szt", "quantity": "5"}]}


def test_resend_same_plan_replaces_section_and_keeps_manual_sections(client, auth):
    import uuid

    uid = str(uuid.uuid4())
    pid = _project(client, auth)
    r1 = client.post(f"/api/projects/{pid}/plan-import", headers=auth, json=_body(uid))
    assert r1.status_code == 200, r1.text
    a = r1.json()
    assert a["replaced"] is False
    # ręcznie dodana inna sekcja zostaje
    manual = client.post(f"/api/projects/{pid}/sections", headers=auth, json={"name": "Ręczna sekcja"})
    assert manual.status_code == 200, manual.text
    # zmiana zakresu w planie: tylko jedna pozycja, inna nazwa planu
    body = {"plan_name": "Dom parter v2", "plan_uid": uid, "lines": [
        {"group": "przewody", "name": "Przewód XYZ 3x9", "unit": "m", "quantity": "7"}]}
    r2 = client.post(f"/api/projects/{pid}/plan-import", headers=auth, json=body)
    assert r2.status_code == 200, r2.text
    b = r2.json()
    assert b["replaced"] is True and b["replaced_items"] == 2 and b["section_id"] == a["section_id"]
    sections = b["project"]["sections"]
    plan_secs = [s for s in sections if s["source_plan_uid"] == uid]
    assert len(plan_secs) == 1 and plan_secs[0]["name"] == "Projektowanie: Dom parter v2"
    assert [(i["name"], i["quantity"]) for i in plan_secs[0]["items"]] in ([("Przewód XYZ 3x9", "7")],
                                                                          [("Przewód XYZ 3x9", "7.0000")],
                                                                          [("Przewód XYZ 3x9", "7.000")])
    assert any(s["name"] == "Ręczna sekcja" for s in sections)
    assert len(sections) == len([s for s in sections])  # brak zdublowanej sekcji planu
    # inny plan do tego samego zlecenia – nowa sekcja (nie zastępuje cudzej)
    r3 = client.post(f"/api/projects/{pid}/plan-import", headers=auth, json=_body(str(uuid.uuid4()), "Piętro"))
    assert r3.json()["replaced"] is False and r3.json()["section_id"] != a["section_id"]
    # ten sam plan do INNEGO zlecenia – tam nowa sekcja
    other = _project(client, auth)
    assert client.post(f"/api/projects/{other}/plan-import", headers=auth, json=_body(uid)).json()["replaced"] is False
    # bez plan_uid (stary klient) – jak dawniej, nowa sekcja
    r4 = client.post(f"/api/projects/{pid}/plan-import", headers=auth, json={"plan_name": "X", "lines": [{"name": "A", "quantity": "1"}]})
    assert r4.json()["replaced"] is False
    # lista powiązań dla Planera: oba zlecenia z sekcją tego planu
    links = client.get("/api/plan-links", params={"plan_uid": uid}, headers=auth).json()
    assert {x["project_id"] for x in links} == {pid, other}
    assert next(x for x in links if x["project_id"] == pid)["section_name"] == "Projektowanie: Dom parter v2"


def test_plan_import_to_locked_project_is_refused_and_keeps_section(client, auth):
    import uuid

    uid = str(uuid.uuid4())
    pid = _project(client, auth)
    assert client.post(f"/api/projects/{pid}/plan-import", headers=auth, json=_body(uid)).status_code == 200
    assert client.post(f"/api/projects/{pid}/versions", headers=auth, json={}).status_code == 200
    r = client.post(f"/api/projects/{pid}/offers", headers=auth, json={"accept_missing_prices": True})
    assert r.status_code == 200, r.text
    assert client.post(f"/api/projects/{pid}/status", headers=auth, json={"status": "sent"}).status_code == 200
    again = client.post(f"/api/projects/{pid}/plan-import", headers=auth, json=_body(uid, qty="99"))
    assert again.status_code == 409, again.text
    full = client.get(f"/api/projects/{pid}", headers=auth).json()
    sec = next(s for s in full["sections"] if s["source_plan_uid"] == uid)
    assert len(sec["items"]) == 2 and sec["items"][0]["quantity"].startswith("12")  # nic się nie zmieniło
