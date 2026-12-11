"""Neutralizacja formuł w eksportach XLSX/CSV (E1-13, M-06)."""

import csv
import io

from openpyxl import load_workbook
from sqlalchemy import select

from app.exports.safe import csv_safe, csv_unescape
from app.models import Project

EVIL = '=HYPERLINK("http://example.invalid","klik")'


def test_csv_helpers():
    for v in ("=1+1", "+48 600", "-5", "@SUM(A1)", "\tx"):
        assert csv_safe(v).startswith("'") and csv_unescape(csv_safe(v)) == v
    assert csv_safe("Przewód") == "Przewód" and csv_safe(12) == 12
    assert csv_unescape("'zwykły") == "'zwykły"


def test_estimate_xlsx_has_no_formulas(client, auth, db):
    pid = db.scalar(select(Project.id).where(Project.is_demo.is_(True)))
    p = client.get(f"/api/projects/{pid}", headers=auth).json()
    r = client.post(f"/api/projects/{pid}/items", headers=auth,
                    json={"section_id": p["sections"][0]["id"], "source_type": "manual", "name": EVIL, "unit": "szt",
                          "quantity": "1", "unit_cost": "1"})
    assert r.status_code == 200, r.text
    x = client.get(f"/api/projects/{pid}/export/xlsx", headers=auth)
    assert x.status_code == 200
    wb = load_workbook(io.BytesIO(x.content))
    found = False
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                assert c.data_type != "f", (ws.title, c.coordinate, c.value)
                found |= c.value == EVIL
    assert found, "tekst zachowany bez zmian"
    item = [i for s in client.get(f"/api/projects/{pid}", headers=auth).json()["sections"] for i in s["items"]
            if i["name"] == EVIL][0]
    client.delete(f"/api/items/{item['id']}", headers=auth)


def test_materials_csv_and_xlsx_export(client, auth):
    r = client.post("/api/materials", headers=auth, json={"code": "EVIL-1", "name": "=1+2", "unit": "szt"})
    assert r.status_code == 200, r.text
    c = client.get("/api/materials/export/csv", headers=auth)
    rows = list(csv.reader(io.StringIO(c.content.decode("utf-8-sig")), delimiter=";"))
    row = next(r for r in rows if r[0] == "EVIL-1")
    assert row[1] == "'=1+2"
    x = client.get("/api/materials/export/xlsx", headers=auth)
    ws = load_workbook(io.BytesIO(x.content)).active
    cell = next(r[1] for r in ws.iter_rows() if r[0].value == "EVIL-1")
    assert cell.value == "=1+2" and cell.data_type == "s"
    # odczyt tego samego CSV przez import przywraca oryginalną nazwę
    from app.routers.materials import _rows_from_upload
    parsed = next(r for r in _rows_from_upload("m.csv", c.content) if r["kod"] == "EVIL-1")
    assert parsed["nazwa"] == "=1+2"
