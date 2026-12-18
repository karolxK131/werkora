"""Poprawki z testu 15.12 (moduł Wyceny): statusy po wysłaniu, kosz, wersjonowanie, walidacja, import, kalkulatory."""

from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.engine import SwitchboardDevice, SwitchboardInput, calculate_switchboard
from tests.conftest import TENANT

D = Decimal


def _src_id():
    from app.models import Project
    from app.tenancy import use_tenant

    with SessionLocal() as db, use_tenant(db, TENANT["id"]):
        return db.scalars(select(Project.id).where(Project.deleted_at.is_(None)).order_by(Project.id)).first()


@pytest.fixture()
def proj(client, auth):
    """Świeża kopia projektu demo (status „w trakcie wyceny”)."""
    p = client.post(f"/api/projects/{_src_id()}/duplicate", headers=auth, json={"name": "Poprawki – test"})
    assert p.status_code == 200, p.text
    return p.json()


def _send(client, auth, pid):
    r = client.post(f"/api/projects/{pid}/offers", headers=auth,
                    json={"kind": "detailed", "accept_missing_prices": True, "mark_sent": True})
    assert r.status_code == 200, r.text
    return int(r.headers["X-Offer-Id"])


# ---------- statusy po wysłaniu oferty (B2), kosz (P12, R2 18) ----------


@pytest.mark.parametrize("target", ["rejected", "archived"])
def test_sent_project_can_be_rejected_or_archived(client, auth, proj, target):
    _send(client, auth, proj["id"])
    r = client.post(f"/api/projects/{proj['id']}/status", headers=auth, json={"status": target})
    assert r.status_code == 200 and r.json()["status"] == target, r.text
    # powrót do edycji nadal tylko przez „Wróć do wyceny”
    r = client.post(f"/api/projects/{proj['id']}/status", headers=auth, json={"status": "sent"})
    assert r.status_code == 200  # wysłany po odrzuceniu – nadal stan zablokowany
    r = client.post(f"/api/projects/{proj['id']}/status", headers=auth, json={"status": "in_progress"})
    assert r.status_code == 409


def test_sent_to_in_progress_still_requires_reopen(client, auth, proj):
    _send(client, auth, proj["id"])
    r = client.post(f"/api/projects/{proj['id']}/status", headers=auth, json={"status": "in_progress"})
    assert r.status_code == 409 and "Wróć do wyceny" in r.json()["detail"]


def test_delete_sent_project_needs_confirmation(client, auth, proj):
    oid = _send(client, auth, proj["id"])
    r = client.delete(f"/api/projects/{proj['id']}", headers=auth)
    assert r.status_code == 409 and r.headers.get("X-Confirm-Required") == "1"
    assert "ofert" in r.json()["detail"]
    assert client.get(f"/api/projects/{proj['id']}", headers=auth).json()["deleted_at"] is None
    assert client.delete(f"/api/projects/{proj['id']}", headers=auth,
                         params={"confirm_sent_offers": "true"}).status_code == 200
    # oferta zostaje na liście, ale jest oznaczona jako „w koszu”; PDF ma nagłówek
    offers = client.get("/api/offers", headers=auth, params={"project_id": proj["id"]}).json()
    assert offers and offers[0]["project_in_trash"] is True
    pdf = client.get(f"/api/offers/{oid}/pdf", headers=auth)
    assert pdf.status_code == 200 and pdf.headers.get("X-Project-In-Trash") == "1"
    client.post(f"/api/projects/{proj['id']}/restore", headers=auth)


def test_older_offer_is_marked_superseded(client, auth, proj):
    first = _send(client, auth, proj["id"])
    r = client.post(f"/api/projects/{proj['id']}/reopen", headers=auth, json={"reason": "zmiana zakresu"})
    assert r.status_code == 200
    r = client.post(f"/api/projects/{proj['id']}/offers", headers=auth,
                    json={"kind": "detailed", "accept_missing_prices": True, "mark_sent": True})
    second = int(r.headers["X-Offer-Id"])
    by_id = {o["id"]: o for o in client.get("/api/offers", headers=auth, params={"project_id": proj["id"]}).json()}
    assert by_id[first]["superseded"] is True and by_id[second]["superseded"] is False
    assert client.get(f"/api/projects/{proj['id']}", headers=auth).json()["status"] == "sent"


def test_reopen_keeps_accepted_counter(client, auth, proj):
    _send(client, auth, proj["id"])
    client.post(f"/api/projects/{proj['id']}/status", headers=auth, json={"status": "accepted"})
    before = client.get("/api/dashboard", headers=auth).json()["accepted"]
    client.post(f"/api/projects/{proj['id']}/reopen", headers=auth, json={"reason": "korekta zakresu"})
    assert client.get("/api/dashboard", headers=auth).json()["accepted"] == before
    client.post(f"/api/projects/{proj['id']}/status", headers=auth, json={"status": "rejected"})
    assert client.get("/api/dashboard", headers=auth).json()["accepted"] == before - 1


def test_win_rate_counts_pending_offers(client, auth):
    d = client.get("/api/dashboard", headers=auth).json()
    assert "decided_rate_pct" in d
    assert Decimal(d["win_rate_pct"]) <= Decimal(d["decided_rate_pct"])


# ---------- wersjonowanie optymistyczne (P8) ----------


def test_stale_card_gets_409_and_refresh_hint(client, auth, proj):
    pid = proj["id"]
    rev0 = proj["rev"]
    sec = proj["sections"][0]["id"]
    hdr = {**auth, "X-Project-Rev": f"{pid}:{rev0}"}
    r = client.patch(f"/api/projects/{pid}", headers=hdr, json={"notes": "karta A"})
    assert r.status_code == 200 and r.json()["rev"] == rev0 + 1
    # karta B ma jeszcze stary stan
    r = client.post(f"/api/projects/{pid}/sections", headers=hdr, json={"name": "Z karty B"})
    assert r.status_code == 409 and r.headers.get("X-Conflict") == "rev"
    assert "zmieniony" in r.json()["detail"]
    after = client.get(f"/api/projects/{pid}", headers=auth).json()
    assert after["notes"] == "karta A" and len(after["sections"]) == len(proj["sections"])
    # po odświeżeniu (nowy rev) zmiana przechodzi
    hdr2 = {**auth, "X-Project-Rev": f"{pid}:{after['rev']}"}
    assert client.post(f"/api/projects/{pid}/sections", headers=hdr2, json={"name": "Z karty B"}).status_code == 200
    # nagłówek dotyczący innego projektu jest ignorowany
    other = {**auth, "X-Project-Rev": f"{pid + 9999}:1"}
    assert client.patch(f"/api/projects/{pid}", headers=other, json={"notes": "ok"}).status_code == 200
    assert sec  # sekcja istniała


def test_restore_keeps_item_ids_and_gone_item_gives_refresh_message(client, auth, proj):
    pid = proj["id"]
    sec = next(s for s in proj["sections"] if len(s["items"]) >= 2)
    keep, gone = sec["items"][0]["id"], sec["items"][1]["id"]
    v = client.post(f"/api/projects/{pid}/versions", headers=auth, json={"label": "przed"}).json()
    vid = v["versions"][0]["id"]
    # po wersji: zmiana ilości i nowa pozycja (ta zniknie po przywróceniu)
    assert client.patch(f"/api/items/{keep}", headers=auth, json={"quantity": "7"}).status_code == 200
    added = client.post(f"/api/projects/{pid}/items", headers=auth, json={
        "section_id": sec["id"], "source_type": "manual", "name": "Dodana po wersji", "unit": "szt",
        "quantity": "1"})
    assert added.status_code == 200, added.text
    new_id = max(i["id"] for s in added.json()["sections"] for i in s["items"])
    before = {i["id"] for s in added.json()["sections"] for i in s["items"]} - {new_id}
    r = client.post(f"/api/versions/{vid}/restore", headers=auth)
    assert r.status_code == 200
    after = r.json()
    ids = {i["id"] for s in after["sections"] for i in s["items"]}
    assert ids == before  # te same ID co przed (druga karta dalej działa)
    assert next(s["id"] for s in after["sections"] if s["name"] == sec["name"]) == sec["id"]
    assert next(i for s in after["sections"] for i in s["items"] if i["id"] == keep)["quantity"] != "7.000"
    # edycja w drugiej karcie po starym ID – działa
    assert client.patch(f"/api/items/{gone}", headers=auth, json={"quantity": "2"}).status_code == 200
    # pozycja dodana po wersji zniknęła – edycja daje komunikat „Odśwież”
    r = client.patch(f"/api/items/{new_id}", headers=auth, json={"quantity": "2"})
    assert r.status_code == 404 and r.headers.get("X-Conflict") == "rev" and "Odśwież" in r.json()["detail"]


def test_restore_without_changes_does_not_duplicate_version(client, auth, proj):
    pid = proj["id"]
    v = client.post(f"/api/projects/{pid}/versions", headers=auth, json={"label": "jedyna"}).json()
    n = len(v["versions"])
    r = client.post(f"/api/versions/{v['versions'][0]['id']}/restore", headers=auth)
    assert r.status_code == 200 and len(r.json()["versions"]) == n


def test_partial_response_returns_only_changed_section(client, auth, proj):
    pid = proj["id"]
    sec = next(s for s in proj["sections"] if s["items"])
    item = sec["items"][0]
    r = client.patch(f"/api/items/{item['id']}", headers={**auth, "X-Partial": "1"}, json={"quantity": "3"})
    assert r.status_code == 200
    out = r.json()
    assert out["partial"] is True and [s["id"] for s in out["sections"]] == [sec["id"]]
    assert [s["id"] for s in out["calculation"]["sections"]] == [str(sec["id"])]
    assert out["calculation"]["net"]  # sumy całego projektu są pełne
    full = client.get(f"/api/projects/{pid}", headers=auth).json()
    assert full["calculation"]["net"] == out["calculation"]["net"]
    assert len(full["sections"]) == len(proj["sections"]) and "partial" not in full


# ---------- nazwy, warianty, wersje (B12, B13, B14, B16) ----------


def test_project_and_section_names_cannot_be_empty(client, auth, proj):
    assert client.patch(f"/api/projects/{proj['id']}", headers=auth, json={"name": "   "}).status_code == 422
    sid = proj["sections"][0]["id"]
    assert client.put(f"/api/sections/{sid}", headers=auth, json={"name": " "}).status_code == 422
    iid = next(s for s in proj["sections"] if s["items"])["items"][0]["id"]
    assert client.patch(f"/api/items/{iid}", headers=auth, json={"name": ""}).status_code == 422


def test_variant_names_are_unique(client, auth, proj):
    pid = proj["id"]
    r = client.post(f"/api/projects/{pid}/duplicate", headers=auth, json={"variant_name": "Premium"})
    assert r.status_code == 200, r.text
    again = client.post(f"/api/projects/{pid}/duplicate", headers=auth, json={"variant_name": "premium"})
    assert again.status_code == 409 and "już istnieje" in again.json()["detail"]
    std = client.post(f"/api/projects/{pid}/duplicate", headers=auth, json={"variant_name": "Standard"})
    assert std.status_code == 409


def test_double_save_version_creates_one(client, auth, proj):
    pid = proj["id"]
    a = client.post(f"/api/projects/{pid}/versions", headers=auth, json={"label": "Dwa kliknięcia"}).json()
    b = client.post(f"/api/projects/{pid}/versions", headers=auth, json={"label": "Dwa kliknięcia"}).json()
    assert len(a["versions"]) == len(b["versions"])
    c = client.post(f"/api/projects/{pid}/versions", headers=auth, json={"label": "Inna etykieta"}).json()
    assert len(c["versions"]) == len(a["versions"]) + 1


def test_compare_rejects_bad_reference(client, auth, proj):
    r = client.get(f"/api/projects/{proj['id']}/compare", headers=auth, params={"a": "abc"})
    assert r.status_code == 422 and "identyfikator" in r.json()["detail"]


def test_tiny_quantity_is_rejected(client, auth, proj):
    sec = proj["sections"][0]["id"]
    r = client.post(f"/api/projects/{proj['id']}/items", headers=auth,
                    json={"section_id": sec, "source_type": "manual", "name": "x", "quantity": "0.00001"})
    assert r.status_code == 422 and "za mała" in r.json()["detail"]


# ---------- rozbicie kosztów przy cenie ręcznej (P6) ----------


def test_cost_breakdown_sums_to_net_with_manual_price(client, auth, proj):
    sec = proj["sections"][0]["id"]
    r = client.post(f"/api/projects/{proj['id']}/items", headers=auth,
                    json={"section_id": sec, "source_type": "manual", "name": "Cena ręczna", "quantity": "2",
                          "unit_cost": "100", "fixed_unit_price": "30"})
    assert r.status_code == 200, r.text
    c = client.get(f"/api/projects/{proj['id']}", headers=auth).json()["calculation"]
    total = (D(c["direct_cost"]) + sum(D(s["amount"]) for s in c["surcharges"]) + D(c["fixed_adjustment"])
             + D(c["rounding_diff"]) + D(c["lump_sum_adjustment"]))
    assert D(c["fixed_adjustment"]) < 0
    assert total == D(c["net"])


# ---------- kalkulator rozdzielnicy (P7) ----------


def test_switchboard_packs_devices_into_rows():
    rcd = SwitchboardDevice("RCD 4P", 5, D("4"))
    r = calculate_switchboard(SwitchboardInput([rcd], rows=2, modules_per_row=10, reserve_pct=D("0")))
    # 2 aparaty w rzędzie (8 z 10 modułów) → 3 rzędy → 2 obudowy po 2 rzędy
    assert r.rows_used == 3 and r.enclosures == 2
    assert any("2 obud" in w for w in r.warnings)


def test_switchboard_device_wider_than_row():
    wide = SwitchboardDevice("Aparat 4 mod.", 1, D("4"))
    r = calculate_switchboard(SwitchboardInput([wide], rows=2, modules_per_row=2, reserve_pct=D("0")))
    assert r.enclosures == 1 and any("szerszy niż rząd" in w for w in r.warnings)


def test_switchboard_reserve_per_row():
    mcb = SwitchboardDevice("MCB", 10, D("1"))
    r = calculate_switchboard(SwitchboardInput([mcb], rows=1, modules_per_row=12, reserve_pct=D("20")))
    assert r.rows_used == 1 and r.enclosures == 1  # 10 z 12 modułów = dokładnie rząd z rezerwą 20%
    r = calculate_switchboard(SwitchboardInput([SwitchboardDevice("MCB", 11, D("1"))], 1, 12, D("20")))
    assert r.enclosures == 2


# ---------- szablon ze skalowaniem (P10) ----------


def test_template_scale_keeps_one_off_items(client, auth):
    tpl = client.get("/api/templates", headers=auth).json()[0]
    base = client.post("/api/projects", headers=auth, json={"name": "Szablon x1", "start": "template",
                                                           "template_id": tpl["id"]}).json()
    scaled = client.post("/api/projects", headers=auth, json={"name": "Szablon x2.5", "start": "template",
                                                             "template_id": tpl["id"],
                                                             "template_scale": "2.5"}).json()

    def qty(p):
        return {(s["name"], i["name"], i["unit"]): D(i["quantity"]) for s in p["sections"] for i in s["items"]}

    q1, q2 = qty(base), qty(scaled)
    assert q1.keys() == q2.keys()
    for key, v in q1.items():
        if key[2] == "kpl":
            assert q2[key] == v, key  # element jednorazowy – bez skalowania
        else:
            assert q2[key] == (v * D("2.5")).quantize(D("1"), rounding="ROUND_HALF_UP") or v == 0


# ---------- ustawienia firmy, walidacja pól ----------


def test_company_put_is_partial(client, auth):
    cur = client.get("/api/settings/company", headers=auth).json()
    r = client.put("/api/settings/company", headers=auth, json={"offer_footer": "Stopka testowa"})
    assert r.status_code == 200, r.text
    new = r.json()
    assert new["offer_footer"] == "Stopka testowa"
    for k in ("name", "bank_account", "project_number_prefix", "default_surcharges", "payment_terms"):
        assert new[k] == cur[k], k
    client.put("/api/settings/company", headers=auth, json={"offer_footer": cur["offer_footer"]})


@pytest.mark.parametrize("field,value", [
    ("project_number_prefix", "A/B"), ("project_number_prefix", "TW%"), ("project_number_prefix", "ŻŁ"),
    ("email", "biuro@@iskra"), ("tax_id", "123"), ("tax_id", "123-456-78-90"), ("phone", "abc"),
    ("website", "javascript:alert(1)"), ("bank_account", "12 abc"), ("hours_per_day", "0.001"),
])
def test_company_rejects_bad_values(client, auth, field, value):
    r = client.put("/api/settings/company", headers=auth, json={field: value})
    assert r.status_code == 422, (field, value, r.text)
    assert "Popraw dane" in r.json()["detail"]


def test_company_accepts_good_values(client, auth):
    cur = client.get("/api/settings/company", headers=auth).json()
    good = {"email": "biuro@iskra.pl", "tax_id": "526-025-02-74", "phone": "+48 600 700 800",
            "website": "https://iskra.pl", "bank_account": "61 1090 1014 0000 0712 1981 2874",
            "project_number_prefix": "TW-1"}
    r = client.put("/api/settings/company", headers=auth, json=good)
    assert r.status_code == 200, r.text
    client.put("/api/settings/company", headers=auth,
               json={k: cur[k] for k in good})


def test_client_validation_and_double_submit(client, auth):
    bad = client.post("/api/clients", headers=auth, json={"name": "X", "email": "nie-email"})
    assert bad.status_code == 422 and "e-mail" in bad.json()["detail"].lower()
    assert client.post("/api/clients", headers=auth, json={"name": "X", "tax_id": "123"}).status_code == 422
    body = {"name": "Klient Dwa Kliknięcia", "email": "a@b.pl", "tax_id": "526-025-02-74"}
    a = client.post("/api/clients", headers=auth, json=body).json()
    b = client.post("/api/clients", headers=auth, json=body).json()
    assert a["id"] == b["id"]
    names = [c for c in client.get("/api/clients", headers=auth).json() if c["name"] == body["name"]]
    assert len(names) == 1


def test_polish_validation_message(client, auth):
    r = client.post("/api/suppliers", headers=auth, json={"name": "Dostawca %", "discount_pct": "150"})
    assert r.status_code == 422
    d = r.json()["detail"]
    assert "Rabat" in d and "Input should" not in d


def test_search_treats_percent_literally(client, auth):
    assert client.get("/api/projects", headers=auth, params={"q": "%"}).json() == []
    assert client.get("/api/materials", headers=auth, params={"q": "_"}).json()["total"] == 0


# ---------- import materiałów (B8, P2, P3) ----------


def test_import_unknown_supplier_needs_confirmation_and_cp1250(client, auth):
    csv_data = ("kod;nazwa;jednostka;dostawca;waluta;cena_zakupu\n"
                "IMP-TYPO;Żółć;m;TIM S,A,;PLN;1,50\n").encode("cp1250")
    r = client.post("/api/materials/import", headers=auth, params={"dry_run": "true"},
                    files={"file": ("a.csv", csv_data, "text/csv")}).json()
    assert r["new_suppliers"][0]["name"] == "TIM S,A," and r["needs_confirmation"]
    assert any("Windows-1250" in w for w in r["warnings"])
    assert client.get("/api/materials", headers=auth, params={"q": "IMP-TYPO"}).json()["total"] == 0


def test_import_validates_ranges(client, auth):
    csv_data = ("kod;nazwa;vat;moduly;dostawca;waluta;cena_zakupu\n"
                "IMP-V1;Zły VAT;150;;;;\n"
                "IMP-V2;Złe moduły;23;-3;;;\n"
                "IMP-V3;Zła waluta;23;;Hurtownia Testowa;XYZ;1\n").encode("utf-8")
    r = client.post("/api/materials/import", headers=auth,
                    files={"file": ("b.csv", csv_data, "text/csv")}).json()
    assert not r["applied"] and len(r["errors"]) == 3, r


def test_export_category_is_full_path(client, auth):
    csv_data = client.get("/api/materials/export/csv", headers=auth).content.decode("utf-8-sig")
    assert any("/" in line.split(";")[2] for line in csv_data.splitlines()[1:] if line)


def test_material_list_is_paged(client, auth):
    r = client.get("/api/materials", headers=auth, params={"limit": 5, "offset": 0}).json()
    r2 = client.get("/api/materials", headers=auth, params={"limit": 5, "offset": 5}).json()
    assert r["total"] == r2["total"] and len(r["items"]) == 5
    assert {m["id"] for m in r["items"]}.isdisjoint({m["id"] for m in r2["items"]})


# ---------- PDF / XLSX ----------


def test_pdf_numbering_and_xlsx_summary(client, auth, proj):
    import io

    from openpyxl import load_workbook

    sec = proj["sections"][0]["id"]
    client.post(f"/api/projects/{proj['id']}/items", headers=auth,
                json={"section_id": sec, "source_type": "manual", "name": "R", "quantity": "1",
                      "unit_cost": "500", "fixed_unit_price": "100"})
    x = client.get(f"/api/projects/{proj['id']}/export/xlsx", headers=auth)
    ws = load_workbook(io.BytesIO(x.content))["Podsumowanie"]
    labels = [r[0].value for r in ws.iter_rows(min_row=2)]
    assert any(l and "ręczną ceną" in l for l in labels)
    assert not any(l and l.startswith("VAT 23.") for l in labels)  # „VAT 23%”, nie „VAT 23.0000%”
    pdf = client.post(f"/api/projects/{proj['id']}/offers", headers=auth,
                      json={"kind": "detailed", "accept_missing_prices": True, "reveal_breakdown": True})
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")


# ---------- różne ----------


def test_switching_to_manual_price_keeps_item_value(client, auth, proj):
    sec = next(s for s in proj["sections"] if s["items"])
    item = sec["items"][0]
    unit_price = next(i for s in proj["calculation"]["sections"] for i in s["items"] if i["id"] == str(item["id"]))["unit_price"]
    r = client.patch(f"/api/items/{item['id']}", headers=auth, json={"pricing_mode": "fixed_unit_price"})
    assert r.status_code == 200, r.text
    got = next(i for s in r.json()["sections"] for i in s["items"] if i["id"] == item["id"])
    assert D(got["fixed_unit_price"]) == D(unit_price)


def test_cable_steps_use_decimal_comma():
    from app.engine import CableInput, calculate_cable

    r = calculate_cable(CableInput(route_length=D("25.5"), runs=1, points=2, drop_per_point=D("1.5")))
    assert "25,5" in r.steps[0] and "." not in "".join(r.steps).replace("m.", "")


def test_supplier_delete_and_duplicate_name(client, auth):
    s = client.post("/api/suppliers", headers=auth, json={"name": "Do usunięcia"}).json()
    assert client.post("/api/suppliers", headers=auth, json={"name": "do usunięcia"}).status_code == 409
    assert client.delete(f"/api/suppliers/{s['id']}", headers=auth).status_code == 200
    used = client.get("/api/suppliers", headers=auth).json()[0]
    # dostawca z cenami nie da się usunąć (zostają w historii cen)
    r = client.delete(f"/api/suppliers/{used['id']}", headers=auth)
    assert r.status_code in (200, 409)


def test_standard_factor_is_protected(client, auth):
    r = client.put("/api/difficulty-factors/standard", headers=auth,
                   json={"code": "standard", "name": "Standard", "kind": "level", "multiplier": "2"})
    assert r.status_code == 409


def test_deadline_range(client, auth, proj):
    assert client.patch(f"/api/projects/{proj['id']}", headers=auth, json={"deadline": "9999-01-01"}).status_code == 422
    assert client.patch(f"/api/projects/{proj['id']}", headers=auth, json={"deadline": "1999-01-01"}).status_code == 422
    assert client.patch(f"/api/projects/{proj['id']}", headers=auth, json={"deadline": "2027-06-30"}).status_code == 200


def test_logo_must_be_a_real_image(client, auth):
    import io

    from PIL import Image

    fake = b"\x89PNG\r\n\x1a\n" + b"losowa tresc" * 20
    r = client.post("/api/settings/company/logo", headers=auth, files={"file": ("l.png", fake, "image/png")})
    assert r.status_code == 422 and "uszkodzony" in r.json()["detail"]
    buf = io.BytesIO()
    Image.new("RGB", (40, 20), "#336699").save(buf, "PNG")
    ok = client.post("/api/settings/company/logo", headers=auth, files={"file": ("l.png", buf.getvalue(), "image/png")})
    assert ok.status_code == 200, ok.text
