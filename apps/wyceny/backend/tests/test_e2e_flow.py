"""Przepływ użytkownika end-to-end przez API (przegląd etapu 1, pkt 7).

Nowy kosztorysant: logowanie -> wymuszona zmiana hasła -> nowy projekt -> pozycje -> kalkulacja
-> zapis ustawień -> oferta PDF -> eksport XLSX -> ponowne otwarcie (te same wartości).
Test przeglądarkowy (Playwright) tego samego przepływu: plan w TESTING_REPORT.md §E2E.
"""

import io
from decimal import Decimal as D

from openpyxl import load_workbook
from sqlalchemy import select

from app.models import Assembly


def test_estimator_full_flow(client, auth, db):
    # 1. konto zakłada administrator, użytkownik loguje się hasłem startowym
    assert client.post("/api/auth/users", headers=auth, json={"email": "e2e@example.com", "name": "Kosztorysant",
                                                             "role": "estimator", "password": "Start-E2E-2026"}
                       ).status_code == 200
    r = client.post("/api/auth/login", data={"username": "e2e@example.com", "password": "Start-E2E-2026"})
    assert r.status_code == 200 and r.json()["user"]["must_change_password"]
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/projects", headers=h).status_code == 403

    # 2. zmiana hasła
    r = client.post("/api/auth/change-password", headers=h,
                    json={"old_password": "Start-E2E-2026", "new_password": "Moje-E2E-2026"})
    assert r.status_code == 200
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}

    # 3. nowy projekt z domyślnymi sekcjami
    r = client.post("/api/projects", headers=h, json={"name": "E2E mieszkanie", "start": "sections",
                                                      "new_client": {"name": "Klient E2E"}})
    assert r.status_code == 200, r.text
    p = r.json()
    pid, sec = p["id"], p["sections"][0]["id"]
    assert p["currency"] == "PLN" and p["calculation"]["net"] in ("0", "0.00")

    # 4. pozycje: zestaw z biblioteki (z formułą ilości) i pozycja ręczna
    asm = db.scalar(select(Assembly).where(Assembly.code == "ZS-GN1"))
    r = client.post(f"/api/projects/{pid}/items", headers=h, json={"section_id": sec, "source_type": "assembly",
                                                                  "source_id": asm.id, "quantity_formula": "4*3"})
    assert r.status_code == 200, r.text
    r = client.post(f"/api/projects/{pid}/items", headers=h, json={"section_id": sec, "source_type": "manual",
                                                                  "name": "Pomiary", "unit": "kpl", "quantity": "1",
                                                                  "unit_cost": "350"})
    assert r.status_code == 200, r.text

    # 5. kalkulacja
    calc = client.get(f"/api/projects/{pid}", headers=h).json()["calculation"]
    items = [i for s in calc["sections"] for i in s["items"]]
    assert len(items) == 2 and D(items[0]["quantity"]) == 12
    assert D(calc["net"]) > 0 and D(calc["gross"]) == D(calc["net"]) + D(calc["vat"])
    assert D(calc["net"]) == sum((D(i["value"]) for i in items), D(0))  # netto = suma wartości pozycji

    # 6. zapis ustawień (VAT 8%, termin) i przeliczenie
    r = client.patch(f"/api/projects/{pid}", headers=h, json={"vat_rate": "8", "execution_time": "2 tygodnie"})
    assert r.status_code == 200
    saved = r.json()["calculation"]
    assert D(saved["vat"]) == (D(saved["net"]) * D("0.08")).quantize(D("0.01"))

    # 7. oferta PDF
    r = client.post(f"/api/projects/{pid}/offers", headers=h, json={"kind": "detailed"})
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
    oid = int(r.headers["X-Offer-Id"])
    again = client.get(f"/api/offers/{oid}/pdf", headers=h)
    assert again.status_code == 200 and again.content[:4] == b"%PDF"

    # 8. eksport XLSX zgodny z kalkulacją
    r = client.get(f"/api/projects/{pid}/export/xlsx", headers=h)
    assert r.status_code == 200
    ws = load_workbook(io.BytesIO(r.content)).worksheets[0]
    names = [row[1].value for row in ws.iter_rows() if row[1].value]
    assert "Pomiary" in names

    # 9. ponowne otwarcie (nowe logowanie) – te same wartości i stan
    t = client.post("/api/auth/login", data={"username": "e2e@example.com", "password": "Moje-E2E-2026"}).json()
    h2 = {"Authorization": f"Bearer {t['access_token']}"}
    reopened = client.get(f"/api/projects/{pid}", headers=h2).json()
    assert reopened["calculation"]["net"] == saved["net"] and reopened["calculation"]["gross"] == saved["gross"]
    assert D(reopened["vat_rate"]) == 8 and reopened["execution_time"] == "2 tygodnie"
    assert reopened["status"] in ("sent", "in_progress") and len(reopened["versions"]) >= 1
