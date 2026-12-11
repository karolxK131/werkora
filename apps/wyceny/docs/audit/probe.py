"""Testy celowane hipotez z audytu (uruchamiane na żywej instancji, baza tymczasowa)."""
import io
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

B = "http://127.0.0.1:8765/api"
c = httpx.Client(base_url=B, timeout=60)


def login(email, pw):
    r = c.post("/auth/login", data={"username": email, "password": pw})
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


A = login("admin@example.com", "Admin12345")
out = {}

projects = c.get("/projects", headers=A).json()
demo = projects[0]
pid = demo["id"]

# 1. Dashboard: mieszane waluty
r = c.post("/projects", headers=A, json={"name": "Probe DE", "country": "DE", "start": "sections"})
de = r.json()
sec_de = de["sections"][0]["id"]
r = c.post(f"/projects/{de['id']}/items", headers=A,
           json={"section_id": sec_de, "source_type": "manual", "name": "Pauschale", "quantity": 1,
                 "fixed_unit_price": 1000})
dash = c.get("/dashboard", headers=A).json()
out["1_dashboard_offers_value"] = {"offers_value": dash["offers_value"], "currencies": dash["currencies"],
                                   "pl_net": demo["total_net"], "de_net": r.json()["total_net"]}

# 2/3. Oferta: ponowne pobranie po zmianie ustawień firmy; viewer + reveal_breakdown
r = c.post(f"/projects/{pid}/offers", headers=A, json={"kind": "detailed", "reveal_breakdown": True})
oid = int(r.headers["X-Offer-Id"])
pdf1 = r.content
comp = c.get("/settings/company", headers=A).json()
body = {k: comp[k] for k in ("name", "address", "tax_id", "email", "phone", "website", "bank_account", "offer_color",
                             "offer_validity_days", "payment_terms", "warranty_terms", "exclusions", "offer_footer",
                             "signature_name", "project_number_prefix", "default_surcharges", "crew_size",
                             "hours_per_day")}
body["payment_terms"] = "ZMIENIONE_WARUNKI_PO_WYSLANIU"
body["name"] = "INNA NAZWA FIRMY"
c.put("/settings/company", headers=A, json=body).raise_for_status()
pdf2 = c.get(f"/offers/{oid}/pdf", headers=A).content
try:
    from pypdf import PdfReader
    t1 = "".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf1)).pages)
    t2 = "".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf2)).pages)
    out["2_offer_redownload"] = {
        "identical_bytes": pdf1 == pdf2,
        "new_terms_in_redownload": "ZMIENIONE_WARUNKI" in t2,
        "new_company_name_in_redownload": "INNA NAZWA" in t2,
        "breakdown_in_original": "Struktura kosztów" in t1,
        "breakdown_in_redownload": "Struktura kosztów" in t2,
    }
except ImportError:
    out["2_offer_redownload"] = {"identical_bytes": pdf1 == pdf2}

c.post("/auth/users", headers=A, json={"email": "view@example.com", "name": "Viewer", "role": "viewer",
                                       "password": "Viewer12345"})
V = login("view@example.com", "Viewer12345")
r = c.get(f"/offers/{oid}/pdf", headers=V, params={"reveal_breakdown": True})
t = "".join(p.extract_text() for p in PdfReader(io.BytesIO(r.content)).pages)
out["3_viewer_reveal_breakdown"] = {"status": r.status_code, "breakdown_visible": "Struktura kosztów" in t}
r = c.get("/auth/users", headers=V)
out["3b_viewer_lists_users"] = {"status": r.status_code, "count": len(r.json())}
r = c.get("/admin/backup", headers=V)
out["3c_viewer_backup"] = r.status_code

# 4. GET jako viewer zapisuje do bazy (updated_at)
before = next(p for p in c.get("/projects", headers=A).json() if p["id"] == pid)["updated_at"]
time.sleep(1.1)
c.get(f"/projects/{pid}", headers=V)
after = next(p for p in c.get("/projects", headers=A).json() if p["id"] == pid)["updated_at"]
out["4_get_changes_updated_at"] = {"before": before, "after": after, "changed": before != after}

# 5. Excel formula injection
full = c.get(f"/projects/{pid}", headers=A).json()
sid = full["sections"][0]["id"]
r = c.post(f"/projects/{pid}/items", headers=A,
           json={"section_id": sid, "source_type": "manual", "name": "=HYPERLINK(\"http://x\",\"klik\")",
                 "quantity": 1, "unit_cost": 1})
inj_item = [i for s in r.json()["sections"] for i in s["items"] if i["name"].startswith("=")][0]
x = c.get(f"/projects/{pid}/export/xlsx", headers=A).content
from openpyxl import load_workbook
wb = load_workbook(io.BytesIO(x))
types = [cell.data_type for row in wb["Kosztorys"].iter_rows() for cell in row
         if isinstance(cell.value, str) and cell.value.startswith("=HYPERLINK")]
out["5_xlsx_formula_injection"] = {"cells_as_formula": types.count("f"), "cells_total": len(types)}
c.delete(f"/items/{inj_item['id']}", headers=A)

# 6. Brak blokady logowania
codes = [c.post("/auth/login", data={"username": "admin@example.com", "password": f"zle{i}"}).status_code
         for i in range(30)]
out["6_bruteforce_30_attempts"] = {"codes": sorted(set(codes)), "still_can_login": bool(login("admin@example.com",
                                                                                              "Admin12345"))}

# 7. Token po zmianie hasła nadal ważny
U = login("view@example.com", "Viewer12345")
c.post("/auth/change-password", headers=U, json={"old_password": "Viewer12345", "new_password": "Viewer99999"})
out["7_old_token_after_pw_change"] = c.get("/auth/me", headers=U).status_code

# 8. Pozycja z ceną stałą: marża bez narzutów kosztowych
r = c.post("/projects", headers=A, json={"name": "Probe marza", "country": "PL", "start": "empty"})
mp = r.json()
c.patch(f"/projects/{mp['id']}", headers=A, json={"surcharges": [
    {"code": "KP", "name": "Koszty pośrednie", "pct": "50", "base": ["M", "R", "S", "T", "D"], "kind": "cost"}]})
r = c.post(f"/projects/{mp['id']}/sections", headers=A, json={"name": "S"})
s2 = r.json()["sections"][0]["id"]
r = c.post(f"/projects/{mp['id']}/items", headers=A, json={"section_id": s2, "source_type": "manual",
                                                          "name": "Stała", "quantity": 1, "unit_cost": 100,
                                                          "fixed_unit_price": 120})
calc = r.json()["calculation"]
out["8_fixed_price_margin"] = {"net": calc["net"], "direct": calc["direct_cost"], "cost_total": calc["cost_total"],
                               "margin": calc["margin"], "note": "KP 50% kosztowy nie obciąża pozycji ze stałą ceną"}

# 9. Sprzęt w innej walucie: brak ostrzeżenia
asm = c.get("/assemblies", headers=A).json()[0]
body = {k: asm[k] for k in ("code", "name", "category", "unit", "description", "tools")}
body["materials"] = [{"material_id": m["material_id"], "quantity": m["quantity"], "waste_pct": m["waste_pct"]}
                     for m in asm["materials"]]
body["labor"] = [{"labor_norm_id": l["labor_norm_id"], "quantity": l["quantity"]} for l in asm["labor"]]
body["equipment"] = [{"name": "Podnośnik", "unit": "mg", "quantity": "1", "unit_cost": "500", "currency": "EUR"}]
c.put(f"/assemblies/{asm['id']}", headers=A, json=body).raise_for_status()
r = c.post(f"/projects/{mp['id']}/items", headers=A, json={"section_id": s2, "source_type": "assembly",
                                                          "source_id": asm["id"], "quantity": 1})
it = [i for s in r.json()["calculation"]["sections"] for i in s["items"] if i["name"] == asm["name"]][0]
eq = [l for l in it["lines"] if l["kind"] == "equipment"]
out["9_equipment_currency_mismatch"] = {"equipment_cost": eq[0]["cost"] if eq else None,
                                        "warnings": it["warnings"]}

# 10. Przeniesienie pozycji między sekcjami
r = c.post(f"/projects/{mp['id']}/sections", headers=A, json={"name": "S2"})
secs = r.json()["sections"]
item_id = secs[0]["items"][0]["id"]
r = c.patch(f"/items/{item_id}", headers=A, json={"section_id": secs[1]["id"]})
after = r.json()["sections"]
out["10_move_item"] = {"status": r.status_code,
                       "in_new_section": any(i["id"] == item_id for i in after[1]["items"]),
                       "still_in_old": any(i["id"] == item_id for i in after[0]["items"])}

# 11. Współbieżność SQLite: równoległe GET (które zapisują) + PATCH
def hit(i):
    if i % 2:
        return c.get(f"/projects/{pid}", headers=A).status_code
    return c.patch(f"/projects/{pid}", headers=A, json={"notes": f"n{i}"}).status_code
with ThreadPoolExecutor(8) as ex:
    codes = list(ex.map(hit, range(40)))
out["11_concurrency_40req"] = {str(k): codes.count(k) for k in set(codes)}

# 12. Wydajność: czas edycji pozycji w projekcie demo i listy materiałów
t0 = time.perf_counter()
c.patch(f"/items/{full['sections'][0]['items'][0]['id']}", headers=A, json={"notes": "x"})
out["12_patch_item_ms"] = round((time.perf_counter() - t0) * 1000)
t0 = time.perf_counter()
c.get("/materials", headers=A, params={"limit": 200})
out["12_materials_list_ms"] = round((time.perf_counter() - t0) * 1000)
nitems = sum(len(s["items"]) for s in full["sections"])
out["12_demo_items"] = nitems

# 13. Ilość poza zakresem Numeric(14,4)
r = c.patch(f"/items/{item_id}", headers=A, json={"quantity": "1e15"})
out["13_huge_quantity"] = r.status_code

# 14. Ujemne współczynniki poziomów w projekcie
r = c.patch(f"/projects/{mp['id']}", headers=A, json={"level_factors": {"standard": "-1"}})
out["14_negative_level_factor"] = {"status": r.status_code,
                                   "labor_hours": r.json().get("calculation", {}).get("labor_hours")}

# 15. Brak endpointu odtwarzania kopii
out["15_restore_endpoint"] = c.post("/admin/restore", headers=A).status_code

print(json.dumps(out, indent=1, ensure_ascii=False))
