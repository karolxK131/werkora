"""Historia zmian ustawień wpływających na wyceny (etap 5b, E5-07).

Każda zmiana ma datę, autora i poprzednią wartość; historia jest niezmienna i izolowana per firma.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.db import SessionLocal
from app.immutability import LockedError
from app.models import SettingsChange
from app.tenancy import use_tenant
from tests.conftest import TENANT, make_user


def _hist(client, auth, **params):
    r = client.get("/api/settings/history", headers=auth, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_labor_rate_change_has_author_old_and_new_value(client, auth):
    name = "Monter historii " + uuid.uuid4().hex[:5]
    t = client.post("/api/labor-trades", headers=auth,
                    json={"name": name, "market": "PL", "currency": "PLN", "hourly_rate": "80.00"}).json()
    r = client.put(f"/api/labor-trades/{t['id']}", headers=auth,
                   json={"name": name, "market": "PL", "currency": "PLN", "hourly_rate": "95.50"})
    assert r.status_code == 200
    rows = _hist(client, auth, entity="labor_trade", entity_key=str(t["id"]))
    assert [x["action"] for x in rows] == ["update", "create"]
    upd = rows[0]
    assert upd["field"] == "hourly_rate" and upd["user"]
    assert float(upd["old_value"]) == 80 and float(upd["new_value"]) == 95.5
    assert upd["changed_at"] and upd["label"] == f"{name} (PL)"
    assert float(rows[1]["new_value"]["hourly_rate"]) == 80

    # zapis bez zmiany wartości nie dokłada wpisów
    client.put(f"/api/labor-trades/{t['id']}", headers=auth,
               json={"name": name, "market": "PL", "currency": "PLN", "hourly_rate": "95.50"})
    assert len(_hist(client, auth, entity="labor_trade", entity_key=str(t["id"]))) == 2


def test_difficulty_factor_create_change_delete(client, auth):
    code = "hist_" + uuid.uuid4().hex[:6]
    body = {"code": code, "name": "Wysokość", "kind": "condition", "multiplier": "1.10"}
    client.put(f"/api/difficulty-factors/{code}", headers=auth, json=body)
    client.put(f"/api/difficulty-factors/{code}", headers=auth, json={**body, "multiplier": "1.25"})
    assert client.delete(f"/api/difficulty-factors/{code}", headers=auth).status_code == 200
    rows = _hist(client, auth, entity="difficulty_factor", entity_key=code)
    assert [x["action"] for x in rows] == ["delete", "update", "create"]
    assert float(rows[1]["old_value"]) == 1.1 and float(rows[1]["new_value"]) == 1.25
    assert float(rows[0]["old_value"]["multiplier"]) == 1.25 and rows[0]["new_value"] is None


def test_company_surcharges_and_terms_are_recorded(client, auth):
    cur = client.get("/api/settings/company", headers=auth).json()
    keep = {k: cur[k] for k in ("name", "address", "tax_id", "email", "phone", "website", "bank_account",
                                "offer_color", "offer_validity_days", "payment_terms", "warranty_terms",
                                "exclusions", "offer_footer", "signature_name", "project_number_prefix",
                                "default_surcharges", "crew_size", "hours_per_day")}
    marker = "Płatność 14 dni – " + uuid.uuid4().hex[:5]
    assert keep["default_surcharges"], "firma testowa ma narzuty domyślne"
    sur = [dict(x) for x in keep["default_surcharges"]]
    sur[0]["pct"] = "17.25" if str(sur[0]["pct"]) not in ("17.25", "17.2500") else "11"
    r = client.put("/api/settings/company", headers=auth,
                   json={**keep, "payment_terms": marker, "default_surcharges": sur})
    assert r.status_code == 200, r.text
    rows = _hist(client, auth, entity="company_settings", limit=50)
    by_field = {x["field"]: x for x in rows if x["action"] == "update"}
    assert by_field["payment_terms"]["new_value"] == marker
    assert by_field["payment_terms"]["old_value"] == keep["payment_terms"]
    assert float(by_field["default_surcharges"]["new_value"][0]["pct"]) == float(sur[0]["pct"])
    assert by_field["default_surcharges"]["old_value"][0]["pct"] == keep["default_surcharges"][0]["pct"] or \
        float(by_field["default_surcharges"]["old_value"][0]["pct"]) == float(keep["default_surcharges"][0]["pct"])
    client.put("/api/settings/company", headers=auth, json=keep)  # przywrócenie (też trafia do historii)


def test_history_is_cost_data_and_per_firm(client, auth):
    emp = make_user(client, auth, "pracownik-hist-ust@example.com", "viewer")
    assert client.get("/api/settings/history", headers=emp).status_code == 403
    assert client.get("/api/settings/history", headers=auth, params={"entity": "materials"}).status_code == 422

    from app.auth import hash_password
    from app.models import User
    from app.tenants import create_tenant

    with SessionLocal() as s:
        u = User(email=f"wl-hist-ust-{uuid.uuid4().hex[:6]}@example.com", name="Inna", role="admin",
                 password_hash=hash_password("Haslo-Innej-Firmy-1"))
        s.add(u)
        s.flush()
        create_tenant(s, "Firma historii ustawień", u)
        s.commit()
        email = u.email
    t = client.post("/api/auth/login", data={"username": email, "password": "Haslo-Innej-Firmy-1"}).json()
    other = {"Authorization": f"Bearer {t['access_token']}"}
    mine = {x["id"] for x in _hist(client, auth, limit=1000)}
    theirs = {x["id"] for x in _hist(client, other, limit=1000)}
    assert mine and not (mine & theirs)


def test_history_cannot_be_altered(client, auth):
    client.put("/api/difficulty-factors/hist_lock", headers=auth,
               json={"code": "hist_lock", "name": "x", "kind": "condition", "multiplier": "1.05"})
    with SessionLocal() as s, use_tenant(s, TENANT["id"]):
        c = s.scalars(select(SettingsChange).order_by(SettingsChange.id.desc())).first()
        c.new_value = {"podmienione": True}
        with pytest.raises(LockedError):
            s.flush()
        s.rollback()
    for sql in ("UPDATE settings_changes SET label = 'x'", "DELETE FROM settings_changes"):
        with SessionLocal() as s, use_tenant(s, TENANT["id"]):
            with pytest.raises(DBAPIError, match="wyceny:"):
                s.execute(text(sql))
            s.rollback()
