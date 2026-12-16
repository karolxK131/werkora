"""RODO po stronie firmy: eksport i anonimizacja danych klienta (etap 7a, E7-04b, J-3)."""
from __future__ import annotations

import io
import json
import zipfile

from sqlalchemy import JSON, String, Text, select

from app.db import Base, SessionLocal
from app.tenancy import use_tenant
from tests.conftest import TENANT

PERSON = {"name": "Zenobia Przykładowska-Rodo", "contact_person": "Zenobia Przykładowska", "email": "zenobia.rodo@example.com",
          "phone": "+48 600 700 811", "address": "ul. Testowa-Rodo 17\n00-950 Warszawa", "tax_id": "PL5260250274",
          "notes": "dzwonić po 16"}
TOKENS = ("Przykładowska", "zenobia.rodo@example.com", "600 700 811", "PL9990001112", "Testowa-Rodo")
RETAINED_TABLES = {"documents", "offers", "project_versions"}  # zatrzymane (J-3) – sprawdzane osobno


def _project_with_client(client, auth):
    from app.models import Project

    c = client.post("/api/clients", headers=auth, json=PERSON).json()
    with SessionLocal() as db, use_tenant(db, TENANT["id"]):
        src = db.scalars(select(Project.id).where(Project.deleted_at.is_(None)).order_by(Project.id)).first()
    p = client.post(f"/api/projects/{src}/duplicate", headers=auth,
                    json={"name": "Dom – Zenobia Przykładowska"}).json()
    r = client.patch(f"/api/projects/{p['id']}", headers=auth,
                     json={"client_id": c["id"], "investment_address": "ul. Testowa-Rodo 17, Warszawa",
                           "notes": "kontakt: zenobia.rodo@example.com"})
    assert r.status_code == 200, r.text
    r = client.post(f"/api/projects/{p['id']}/versions", headers=auth, json={"label": "dla Przykładowska"})
    assert r.status_code == 200, r.text
    r = client.post(f"/api/projects/{p['id']}/offers", headers=auth,
                    json={"kind": "detailed", "accept_missing_prices": True, "mark_sent": True})
    assert r.status_code == 200, r.text
    return c, p, r.content


def _leaks(tenant_id) -> list[str]:
    """Każda kolumna tekstowa/JSON każdej tabeli firmy (poza zatrzymanymi) – szukanie tokenów klienta."""
    found = []
    with SessionLocal() as db, use_tenant(db, tenant_id):
        for m in Base.registry.mappers:
            t = m.local_table
            if t.name in RETAINED_TABLES or "tenant_id" not in t.c:
                continue
            cols = [c for c in t.c if isinstance(c.type, (String, Text, JSON)) or "JSON" in type(c.type).__name__]
            if not cols:
                continue
            for row in db.scalars(select(m.class_)).all():
                for c in cols:
                    v = getattr(row, m.get_property_by_column(c).key)
                    s = json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v
                    if s and any(tok.lower() in s.lower() for tok in TOKENS):
                        found.append(f"{t.name}.{c.name}#{row.id}")
    return found


def test_export_and_anonymize_client(client, auth):
    c, p, pdf = _project_with_client(client, auth)
    assert _leaks(TENANT["id"])  # przed anonimizacją dane są (kontrola samego testu)

    r = client.get(f"/api/clients/{c['id']}/export", headers=auth)
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    z = zipfile.ZipFile(io.BytesIO(r.content))
    data = json.loads(z.read("dane.json"))
    assert data["client"]["email"] == PERSON["email"] and data["projects"][0]["id"] == p["id"]
    pdfs = [n for n in z.namelist() if n.startswith("oferty/")]
    assert len(pdfs) == 1 and z.read(pdfs[0]) == pdf  # ta sama oferta, co wysłana

    assert client.post(f"/api/clients/{c['id']}/anonymize", headers=auth,
                       json={"confirm_name": "inna nazwa"}).status_code == 400
    r = client.post(f"/api/clients/{c['id']}/anonymize", headers=auth, json={"confirm_name": PERSON["name"]})
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["projects"] == 1 and s["retained_offers"] == 1 and s["retention_years"] == 6

    assert _leaks(TENANT["id"]) == []
    cl = next(x for x in client.get("/api/clients", headers=auth).json() if x["id"] == c["id"])
    assert cl["anonymized_at"] and cl["email"] == "" and cl["name"].startswith("Klient zanonimizowany")
    # zatrzymane do końca okresu przechowywania: oferta (ten sam PDF) i zatwierdzona wersja
    offers = [o for o in client.get("/api/offers", headers=auth).json() if o["project_id"] == p["id"]]
    assert client.get(f"/api/offers/{offers[0]['id']}/pdf", headers=auth).content == pdf
    # projekt zablokowany (oferta wysłana) – zwykła edycja nadal zabroniona
    assert client.patch(f"/api/projects/{p['id']}", headers=auth, json={"notes": "x"}).status_code == 409
    # ponowne uzupełnienie danych zanonimizowanego klienta – odmowa
    assert client.put(f"/api/clients/{c['id']}", headers=auth, json=PERSON).status_code == 409
    assert client.post(f"/api/clients/{c['id']}/anonymize", headers=auth,
                       json={"confirm_name": cl["name"]}).status_code == 409


def test_client_gdpr_routes_need_admin(client, auth, viewer):
    c = client.post("/api/clients", headers=auth, json={"name": "Klient uprawnień RODO"}).json()
    assert client.get(f"/api/clients/{c['id']}/export", headers=viewer).status_code == 403
    assert client.post(f"/api/clients/{c['id']}/anonymize", headers=viewer,
                       json={"confirm_name": "Klient uprawnień RODO"}).status_code == 403


def test_scrub_json_keeps_numbers_but_removes_phone_and_nip():
    """Test Werkory 15.12: człon nazwy klienta „1000” nie może zepsuć ilości „1000.0000” w wersji."""
    from app.gdpr import MARK, scrub_json
    toks = ["Hurt 1000", "1000", "600700811", "PL9990001112"]
    out = scrub_json({"qty": "1000.0000", "price": "12.50", "tel": "600700811", "nip": "9990001112",
                      "opis": "dla Hurt 1000"}, toks)
    assert out["qty"] == "1000.0000" and out["price"] == "12.50"
    assert out["tel"] == MARK and out["nip"] == MARK and MARK in out["opis"]


def test_material_import_rejects_nan():
    from app.routers.materials import _dec
    import pytest as _p
    for bad in ("NaN", "nan", "Infinity", "-inf"):
        with _p.raises(ValueError):
            _dec(bad)
    assert str(_dec("1 234,50")) == "1234.50"
