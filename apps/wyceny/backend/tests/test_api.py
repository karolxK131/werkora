"""Testy integracyjne API: przepływ z kryteriów ukończenia (pkt 27 zlecenia)."""

import io
from decimal import Decimal as D

from openpyxl import load_workbook
from sqlalchemy import select

from app.models import Assembly, Material


def _create_project(client, auth, **kw):
    body = {"name": "Mieszkanie testowe", "new_client": {"name": "Anna Testowa", "phone": "500 000 000"},
            "object_type": "Mieszkanie", "area_m2": "62", "start": "sections", **kw}
    r = client.post("/api/projects", json=body, headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


def _asm(db, code):
    return db.scalar(select(Assembly).where(Assembly.code == code))


def test_requires_login(client):
    assert client.get("/api/projects").status_code == 401


def test_full_workflow(client, auth, db, de_enabled):
    # 1-3: projekt, klient, rodzaj instalacji
    p = _create_project(client, auth, installation_type="Instalacja elektryczna")
    pid = p["id"]
    assert p["client"]["name"] == "Anna Testowa"
    assert len(p["sections"]) == 12
    sec_gn = next(s for s in p["sections"] if s["name"] == "Instalacja gniazd 230 V")

    # 5: zestaw montażowy, ilość z przedmiaru (wyrażenie)
    r = client.post(f"/api/projects/{pid}/items", headers=auth, json={
        "section_id": sec_gn["id"], "source_type": "assembly", "source_id": _asm(db, "ZS-GN1").id,
        "quantity_formula": "3*4 + 2"})
    assert r.status_code == 200, r.text
    p = r.json()
    item = p["sections"][1]["items"][0]
    assert D(item["quantity"]) == 14
    assert p["status"] == "in_progress"

    # 4: dodanie materiału
    mat = db.scalar(select(Material).where(Material.code == "PRZ-YDYP-325"))
    r = client.post(f"/api/projects/{pid}/items", headers=auth, json={
        "section_id": sec_gn["id"], "source_type": "material", "source_id": mat.id, "quantity": "120"})
    assert r.status_code == 200

    # 6: zmiana ilości materiału w zestawie (składnik)
    comp = item["components"][0]
    r = client.patch(f"/api/components/{comp['id']}", headers=auth, json={"qty_per_unit": "2"})
    assert r.status_code == 200
    # 7: ustawienie czasu pracy (norma w składniku robocizny)
    lab = next(c for c in item["components"] if c["kind"] == "labor")
    r = client.patch(f"/api/components/{lab['id']}", headers=auth, json={"norm_hours": "0.5"})
    assert r.status_code == 200

    # 10: narzuty
    r = client.patch(f"/api/projects/{pid}", headers=auth, json={"surcharges": [
        {"code": "NM", "name": "Narzut materiały", "pct": "15", "base": ["M"], "kind": "profit"},
        {"code": "NR", "name": "Narzut robocizna", "pct": "30", "base": ["R"], "kind": "profit"},
    ]})
    assert r.status_code == 200, r.text
    calc = r.json()["calculation"]
    # 8, 9, 11: koszty, netto, brutto
    m, rr = D(calc["costs"]["M"]), D(calc["costs"]["R"])
    assert m > 0 and rr > 0
    assert D(calc["net"]) == D(calc["direct_cost"]) + sum(D(s["amount"]) for s in calc["surcharges"]) + \
        D(calc["rounding_diff"])
    assert D(calc["gross"]) == D(calc["net"]) + D(calc["vat"])

    # niepoprawny narzut (podwójne naliczenie) jest odrzucany
    r = client.patch(f"/api/projects/{pid}", headers=auth, json={"surcharges": [
        {"code": "Z", "name": "Zysk", "pct": "10", "base": ["M", "M"]}]})
    assert r.status_code == 422

    # 12-13: zapis i ponowne otwarcie
    net_before = calc["net"]
    r = client.get(f"/api/projects/{pid}", headers=auth)
    assert r.json()["calculation"]["net"] == net_before

    # 17: wersja
    r = client.post(f"/api/projects/{pid}/versions", headers=auth, json={"label": "Pierwsza oferta"})
    v1 = r.json()["versions"][0]
    assert v1["net"] == net_before

    # 14: zmiana pozycji
    r = client.patch(f"/api/items/{item['id']}", headers=auth, json={"quantity": "20"})
    assert r.json()["calculation"]["net"] != net_before

    # porównanie wersji
    r = client.get(f"/api/projects/{pid}/compare", params={"a": v1["id"], "b": "current"}, headers=auth)
    cmp = r.json()
    changed = [x for x in cmp["items"] if x["status"] == "changed"]
    assert changed and changed[0]["qty_a"] == "14.0000" and D(changed[0]["qty_b"]) == 20

    # 15: oferta PDF
    r = client.post(f"/api/projects/{pid}/offers", headers=auth, json={"kind": "detailed"})
    assert r.status_code == 200, r.text
    assert r.content[:4] == b"%PDF"
    assert len(r.content) > 3000
    r2 = client.post(f"/api/projects/{pid}/offers", headers=auth, json={"kind": "simple", "language": "de"})
    assert r2.content[:4] == b"%PDF"

    # 16: Excel
    r = client.get(f"/api/projects/{pid}/export/xlsx", headers=auth)
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Kosztorys", "Podsumowanie", "Zestawienie materiałów", "Szczegóły obliczeń"]
    summary = {row[0].value: row[3].value for row in wb["Podsumowanie"].iter_rows(min_row=2) if row[0].value}
    cur = client.get(f"/api/projects/{pid}", headers=auth).json()["calculation"]
    assert D(str(summary["Cena netto"])) == D(cur["net"])
    assert D(str(summary["Cena brutto"])) == D(cur["gross"])

    # 18: historia
    h = client.get(f"/api/projects/{pid}/history", headers=auth).json()
    actions = {x["action"] for x in h}
    assert {"create", "add_item", "update_component", "update", "create_version", "create_offer"} <= actions

    # przywrócenie wersji nie gubi bieżącego stanu
    n_versions = len(client.get(f"/api/projects/{pid}", headers=auth).json()["versions"])
    r = client.post(f"/api/versions/{v1['id']}/restore", headers=auth)
    assert r.json()["calculation"]["net"] == net_before
    # bieżący stan = ostatnia wersja (oferta), więc kopia nie jest dublowana (D19 z testu 15.12)
    assert len(r.json()["versions"]) == n_versions


def test_assembly_change_does_not_alter_existing_projects(client, auth, db):
    p = _create_project(client, auth, name="Snapshot")
    sec = p["sections"][0]
    a = _asm(db, "ZS-LJ")
    p = client.post(f"/api/projects/{p['id']}/items", headers=auth, json={
        "section_id": sec["id"], "source_type": "assembly", "source_id": a.id, "quantity": "5"}).json()
    net = p["calculation"]["net"]
    full = client.get(f"/api/assemblies/{a.id}", headers=auth).json()
    body = {k: full[k] for k in ("code", "name", "category", "unit", "description", "tools")}
    body["materials"] = [{"material_id": m["material_id"], "quantity": "3", "waste_pct": "0"} for m in full["materials"]]
    body["labor"] = [{"labor_norm_id": l["labor_norm_id"], "quantity": "4"} for l in full["labor"]]
    r = client.put(f"/api/assemblies/{a.id}", headers=auth, json=body)
    assert r.json()["version"] == full["version"] + 1
    assert client.get(f"/api/projects/{p['id']}", headers=auth).json()["calculation"]["net"] == net
    # przywrócenie zestawu
    body["materials"] = [{"material_id": m["material_id"], "quantity": m["quantity"], "waste_pct": m["waste_pct"]}
                         for m in full["materials"]]
    body["labor"] = [{"labor_norm_id": l["labor_norm_id"], "quantity": l["quantity"]} for l in full["labor"]]
    client.put(f"/api/assemblies/{a.id}", headers=auth, json=body)


def test_price_history_and_project_snapshot(client, auth, db):
    mat = db.scalar(select(Material).where(Material.code == "OSP-LS"))
    sup = client.post("/api/suppliers", headers=auth, json={"name": "Hurtownia Testowa", "currency": "PLN",
                                                             "discount_pct": "10"}).json()
    p = _create_project(client, auth, name="Ceny")
    sec = p["sections"][0]
    p = client.patch(f"/api/projects/{p['id']}", headers=auth, json={"preferred_supplier_id": sup["id"]}).json()
    # cena katalogowa 20 z rabatem 10% -> zakup 18
    r = client.post(f"/api/materials/{mat.id}/prices", headers=auth, json={
        "supplier_id": sup["id"], "currency": "PLN", "list_price": "20"})
    assert r.status_code == 200
    assert any(x["purchase_price"] == "18.0000" for x in r.json()["comparison"])
    p = client.post(f"/api/projects/{p['id']}/items", headers=auth, json={
        "section_id": sec["id"], "source_type": "material", "source_id": mat.id, "quantity": "1"}).json()
    comp = p["sections"][0]["items"][0]["components"][0]
    assert D(comp["unit_cost"]) == D("18") and comp["supplier_name"] == "Hurtownia Testowa"
    # nowa cena nie zmienia projektu automatycznie
    client.post(f"/api/materials/{mat.id}/prices", headers=auth, json={
        "supplier_id": sup["id"], "currency": "PLN", "purchase_price": "25"})
    again = client.get(f"/api/projects/{p['id']}", headers=auth).json()
    assert D(again["sections"][0]["items"][0]["components"][0]["unit_cost"]) == D("18")
    hist = client.get(f"/api/materials/{mat.id}", headers=auth).json()["price_history"]
    assert len([h for h in hist if h["supplier_id"] == sup["id"]]) == 2
    # świadoma aktualizacja cen
    r = client.post(f"/api/projects/{p['id']}/refresh-prices", headers=auth, json={}).json()
    assert r["price_changes"][0]["new"] == "25.0000"


def test_no_price_transfer_between_markets(client, auth, db, de_enabled):
    p = _create_project(client, auth, name="Projekt DE", country="DE")
    assert p["currency"] == "EUR" and D(p["vat_rate"]) == 19
    sec = p["sections"][0]
    p = client.post(f"/api/projects/{p['id']}/items", headers=auth, json={
        "section_id": sec["id"], "source_type": "assembly", "source_id": _asm(db, "ZS-GN1").id,
        "quantity": "1"}).json()
    comps = p["sections"][0]["items"][0]["components"]
    assert all("EUR" in c["supplier_name"] for c in comps if c["kind"] == "material")
    lab = [c for c in comps if c["kind"] == "labor"][0]
    assert D(lab["unit_cost"]) == D("55")  # stawka DEMO dla DE, nie PL


def test_import_export_materials(client, auth):
    csv_data = ("kod;nazwa;kategoria;jednostka;dostawca;waluta;cena_zakupu;zyly;przekroj\n"
                "IMP-1;Przewód importowany 3x1,5;Przewody i kable/Import;m;Hurtownia CSV;PLN;2,15;3;1.5\n"
                "IMP-2;Bez ceny;Osprzęt instalacyjny;szt;;;;;\n").encode("utf-8")
    # nieznany dostawca (np. literówka) nie jest zakładany po cichu – najpierw potwierdzenie
    r = client.post("/api/materials/import", headers=auth,
                    files={"file": ("cennik.csv", csv_data, "text/csv")})
    assert r.status_code == 200 and not r.json()["applied"] and r.json()["needs_confirmation"], r.text
    assert [x["name"] for x in r.json()["new_suppliers"]] == ["Hurtownia CSV"]
    r = client.post("/api/materials/import", headers=auth, params={"confirm_new_suppliers": "true"},
                    files={"file": ("cennik.csv", csv_data, "text/csv")})
    assert r.status_code == 200 and r.json()["applied"], r.text
    assert r.json()["created"] == 2 and r.json()["prices"] == 1
    lst = client.get("/api/materials", params={"q": "IMP-1"}, headers=auth).json()
    assert lst["items"][0]["current_prices"][0]["purchase_price"] == "2.1500"
    assert lst["items"][0]["attributes"]["zyly"] == "3"
    bad = client.post("/api/materials/import", headers=auth,
                      files={"file": ("x.csv", b"kod;nazwa;cena_zakupu\nX;Y;12\n", "text/csv")}).json()
    assert not bad["applied"] and bad["errors"]
    x = client.get("/api/materials/export/xlsx", headers=auth)
    wb = load_workbook(io.BytesIO(x.content))
    assert wb.active["A1"].value == "kod"


def test_material_in_use_cannot_be_deleted(client, auth, db):
    mat = db.scalar(select(Material).where(Material.code == "OSP-GN-1"))
    r = client.delete(f"/api/materials/{mat.id}", headers=auth)
    assert r.status_code == 409


def test_soft_delete_and_restore(client, auth):
    p = _create_project(client, auth, name="Do kosza")
    assert client.delete(f"/api/projects/{p['id']}", headers=auth).status_code == 200
    assert client.get(f"/api/projects/{p['id']}", headers=auth).json()["deleted_at"]
    lst = client.get("/api/projects", params={"q": "Do kosza"}, headers=auth).json()
    assert lst == []
    client.post(f"/api/projects/{p['id']}/restore", headers=auth)
    assert client.get("/api/projects", params={"q": "Do kosza"}, headers=auth).json()


def test_template_and_variants(client, auth, db):
    t = [x for x in client.get("/api/templates", headers=auth).json() if x["name"] == "Mieszkanie 50 m²"][0]
    p = _create_project(client, auth, name="Z szablonu", start="template", template_id=t["id"])
    assert sum(len(s["items"]) for s in p["sections"]) > 5
    assert D(p["calculation"]["net"]) > 0
    v = client.post(f"/api/projects/{p['id']}/duplicate", headers=auth, json={"variant_name": "Premium"}).json()
    assert v["variant_name"] == "Premium"
    vs = client.get(f"/api/projects/{v['id']}/variants", headers=auth).json()
    assert len(vs) == 2


def test_cable_and_switchboard_calculators(client, auth, db):
    p = _create_project(client, auth, name="Kalkulatory")
    sec = p["sections"][4]
    cable = db.scalar(select(Material).where(Material.code == "PRZ-YDYP-325"))
    peszel = db.scalar(select(Material).where(Material.code == "OSP-PES20"))
    r = client.post(f"/api/projects/{p['id']}/cable-calculator", headers=auth, json={
        "section_id": sec["id"], "add_to_project": True, "cable_material_id": cable.id,
        "conduit_material_id": peszel.id, "route_length": "20", "points": 4, "drop_per_point": "1.5",
        "end_allowance": "0.3", "reserve_pct": "10", "method": "peszle"})
    assert r.status_code == 200, r.text
    assert r.json()["cable_result"]["cable_length"] == "31"  # (20+6+1,5)×1,1=30,25 → 31
    mcb = db.scalar(select(Material).where(Material.code == "RZ-MCB-B16"))
    rcd = db.scalar(select(Material).where(Material.code == "RZ-RCD-4P40"))
    r = client.post(f"/api/projects/{p['id']}/switchboard-calculator", headers=auth, json={
        "rows": 2, "modules_per_row": 12, "devices": [{"material_id": mcb.id, "quantity": 14},
                                                     {"material_id": rcd.id, "quantity": 2}]})
    res = r.json()["result"]
    assert res["modules_used"] == "22" and res["enclosures"] == 2


def test_viewer_cannot_edit(client, auth):
    client.post("/api/auth/users", headers=auth, json={"email": "view@example.com", "name": "Podgląd",
                                                       "role": "viewer", "password": "Podglad-12345"})
    t = client.post("/api/auth/login", data={"username": "view@example.com", "password": "Podglad-12345"}).json()
    h = {"Authorization": f"Bearer {t['access_token']}"}
    # konto założone przez administratora: najpierw wymuszona zmiana hasła (E1-05)
    assert t["user"]["must_change_password"] is True
    assert client.get("/api/projects", headers=h).status_code == 403
    r = client.post("/api/auth/change-password", headers=h,
                    json={"old_password": "Podglad-12345", "new_password": "Podglad-Nowe-2026"})
    assert r.status_code == 200, r.text
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/projects", headers=h).status_code == 200
    assert client.post("/api/projects", headers=h, json={"name": "x"}).status_code == 403


def test_dashboard_and_backup(client, auth):
    d = client.get("/api/dashboard", headers=auth).json()
    assert d["projects_total"] >= 1 and len(d["monthly"]) == 6
    b = client.get("/api/admin/backup", headers=auth)
    assert b.status_code == 200 and "password_hash" not in b.text


def test_assembly_preview(client, auth, db):
    a = _asm(db, "ZS-GN1-K")
    r = client.get(f"/api/assemblies/{a.id}/preview", headers=auth).json()
    assert D(r["costs"]["M"]) > 0 and D(r["unit_price"]) > D(r["direct_cost"])
