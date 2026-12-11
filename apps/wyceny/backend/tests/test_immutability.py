"""Niezmienność wystawionych wycen (etap 5b, E5-05).

Po wysłaniu oferty zmieniamy wszystko, co wpływa na wyceny: ceny materiałów, stawki robocizny, współczynniki
trudności, narzuty domyślne, warunki i dane firmy (z logo), skład zestawu – a na końcu podmieniamy silnik
obliczeń na „zepsuty”. Zatwierdzona wersja (dane i sumy), sumy projektu i pobrany PDF muszą zostać bez zmian
co do grosza i bajtu. Osobna firma, żeby zmiany ustawień nie wpływały na inne testy.
"""

from __future__ import annotations

import hashlib
import io
import uuid
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.db import SessionLocal


@pytest.fixture(scope="module")
def firm(client):
    from app.auth import hash_password
    from app.models import Project, User
    from app.seed import seed_demo
    from app.tenancy import use_tenant
    from app.tenants import create_tenant

    suffix = uuid.uuid4().hex[:6]
    with SessionLocal() as db:
        o = User(email=f"wlasciciel-n-{suffix}@example.com", name="Właściciel N", role="admin",
                 password_hash=hash_password("Haslo-Firmy-N-1"))
        db.add(o)
        db.flush()
        t = create_tenant(db, "Firma N (niezmienność)", o, examples=True)
        with use_tenant(db, t.id):
            seed_demo(db, o)
        db.commit()
        tid, email = t.id, o.email
        with use_tenant(db, tid):
            pid = db.scalars(select(Project.id).order_by(Project.id)).first()
    r = client.post("/api/auth/login", data={"username": email, "password": "Haslo-Firmy-N-1"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    r = client.post(f"/api/projects/{pid}/offers", headers=h,
                    json={"kind": "detailed", "accept_missing_prices": True, "mark_sent": True})
    assert r.status_code == 200, r.text
    full = client.get(f"/api/projects/{pid}", headers=h).json()
    assert full["locked"]
    vid = full["versions"][0]["id"]
    return {"tid": tid, "pid": pid, "h": h, "oid": int(r.headers["X-Offer-Id"]), "pdf": r.content, "vid": vid,
            "version": client.get(f"/api/versions/{vid}", headers=h).json(), "project": full}


def _change_everything(client, firm):
    from PIL import Image

    from app.models import (Assembly, CompanySettings, DifficultyFactor, LaborTrade, Material, MaterialPrice,
                            Supplier)
    from app.tenancy import use_tenant

    buf = io.BytesIO()
    Image.new("RGB", (30, 30), (0, 120, 0)).save(buf, "PNG")
    with SessionLocal() as db, use_tenant(db, firm["tid"]):
        c = db.scalars(select(CompanySettings)).one()
        c.name, c.payment_terms, c.warranty_terms = "Inna nazwa firmy", "Przedpłata 100%", "Brak gwarancji"
        c.logo, c.logo_mime = buf.getvalue(), "image/png"
        c.default_surcharges = [{**s, "pct": str(Decimal(str(s["pct"])) + 10)} for s in c.default_surcharges]
        for t in db.scalars(select(LaborTrade)):
            t.hourly_rate = t.hourly_rate * 2 + 5
        for f in db.scalars(select(DifficultyFactor)):
            f.multiplier = f.multiplier + Decimal("0.5")
        sup = db.scalars(select(Supplier)).first()
        for m in db.scalars(select(Material)):
            db.add(MaterialPrice(material_id=m.id, supplier_id=sup.id, currency="PLN", purchase_price=Decimal("777")))
        db.commit()
        aid = db.scalars(select(Assembly.id).order_by(Assembly.id)).first()
    a = client.get(f"/api/assemblies/{aid}", headers=firm["h"]).json()
    body = {k: a[k] for k in ("code", "name", "category", "unit", "description", "tools")}
    body["materials"] = [{"material_id": m["material_id"], "quantity": str(Decimal(str(m["quantity"])) * 4)}
                         for m in a["materials"]]
    body["labor"] = [{"labor_norm_id": x["labor_norm_id"], "quantity": "9"} for x in a["labor"]]
    body["equipment"] = []
    r = client.put(f"/api/assemblies/{aid}", headers=firm["h"], json=body)
    assert r.status_code == 200, r.text


def test_issued_estimate_survives_every_settings_change(client, firm):
    _change_everything(client, firm)
    h, before = firm["h"], firm["version"]

    after = client.get(f"/api/versions/{firm['vid']}", headers=h).json()
    assert after["data"] == before["data"]  # migawka wersji – bez zmian
    assert after["totals"] == before["totals"]  # sumy wiążące – co do grosza
    assert after["recalculation_differs"] == {}  # przeliczenie migawki daje te same sumy

    p = client.get(f"/api/projects/{firm['pid']}", headers=h).json()
    assert p["calculation"]["net"] == firm["project"]["calculation"]["net"]
    assert p["calculation"]["gross"] == firm["project"]["calculation"]["gross"]
    assert p["sections"] == firm["project"]["sections"]

    pdf = client.get(f"/api/offers/{firm['oid']}/pdf", headers=h)
    assert pdf.status_code == 200
    assert hashlib.sha256(pdf.content).hexdigest() == hashlib.sha256(firm["pdf"]).hexdigest()


def test_broken_engine_cannot_change_issued_figures(client, firm, monkeypatch):
    """Podmiana silnika: sumy wiążące i dokument bez zmian, a różnica przeliczenia jest pokazana, nie ukryta."""
    from app import engine as E
    from app.services import estimate

    real = E.calculate_estimate

    def broken(inp):
        r = real(inp)
        r.net = r.net * 2 + Decimal("0.01")
        r.gross = r.gross * 2
        return r

    monkeypatch.setattr(estimate.E, "calculate_estimate", broken)
    h = firm["h"]
    v = client.get(f"/api/versions/{firm['vid']}", headers=h).json()
    assert v["totals"] == firm["version"]["totals"]
    assert set(v["recalculation_differs"]) >= {"net", "gross"}  # rozjazd wykryty
    pdf = client.get(f"/api/offers/{firm['oid']}/pdf", headers=h)
    assert pdf.content == firm["pdf"]


def test_reopen_and_restore_reproduces_issued_totals(client, firm):
    """„Wróć do wyceny” + przywrócenie zatwierdzonej wersji: projekt liczy się dokładnie jak wystawiona oferta."""
    h, pid = firm["h"], firm["pid"]
    r = client.post(f"/api/projects/{pid}/reopen", headers=h, json={"reason": "Klient prosi o korektę"})
    assert r.status_code == 200, r.text
    client.patch(f"/api/projects/{pid}", headers=h, json={"name": "zmieniona po powrocie"})
    r = client.post(f"/api/versions/{firm['vid']}/restore", headers=h)
    assert r.status_code == 200, r.text
    p = client.get(f"/api/projects/{pid}", headers=h).json()
    totals = firm["version"]["totals"]
    assert p["calculation"]["net"] == totals["net"] and p["calculation"]["gross"] == totals["gross"]
    # wersja nadal zatwierdzona i nietknięta, oferta ta sama
    v = client.get(f"/api/versions/{firm['vid']}", headers=h).json()
    assert v["status"] == "approved" and v["data"] == firm["version"]["data"]
    assert client.get(f"/api/offers/{firm['oid']}/pdf", headers=h).content == firm["pdf"]
