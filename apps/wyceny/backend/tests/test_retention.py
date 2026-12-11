"""Okresy przechowywania (etap 7a, E7-04e, J-3/J-5)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, update

from app.db import SessionLocal
from app.models import AuditLog, Document, Offer, ProjectVersion, UserSession
from app.purge import owner_engine, set_conn_tenant
from app.tenancy import all_tenants, use_tenant
from tests.conftest import TENANT
from tests.test_gdpr import _project_with_client


def _owner_exec(stmt, tid=None):
    eng = owner_engine()
    with eng.begin() as conn:
        set_conn_tenant(conn, tid)
        r = conn.execute(stmt)
        n = r.rowcount
    eng.dispose()
    return n


def test_retention_dry_run_and_run(client, auth):
    from app.retention import run

    tid = TENANT["id"]
    # klient z ofertą, zanonimizowany; oferta „wystawiona” 7 lat temu (okres domyślny 6 lat)
    c, p, _ = _project_with_client(client, auth)
    r = client.post(f"/api/clients/{c['id']}/anonymize", headers=auth, json={"confirm_name": c["name"]})
    assert r.status_code == 200, r.text
    with SessionLocal() as db, use_tenant(db, tid):
        off = db.scalar(select(Offer).where(Offer.project_id == p["id"]))
        oid, vid, did, key = off.id, off.version_id, off.document_id, off.document.storage_key
    long_ago = datetime.now(timezone.utc) - timedelta(days=7 * 366)
    _owner_exec(update(Offer.__table__).where(Offer.__table__.c.id == oid).values(issued_at=long_ago), tid)
    # druga, równie stara oferta klienta NIEzanonimizowanego – zostaje (retencja dotyczy tylko J-3)
    c2 = client.post("/api/clients", headers=auth, json={"name": "Klient bez wniosku"}).json()
    p2 = client.post(f"/api/projects/{p['id']}/duplicate", headers=auth, json={"name": "Drugi"}).json()
    client.post(f"/api/projects/{p2['id']}/reopen", headers=auth, json={"reason": "test retencji"})
    assert client.patch(f"/api/projects/{p2['id']}", headers=auth, json={"client_id": c2["id"]}).status_code == 200
    r2 = client.post(f"/api/projects/{p2['id']}/offers", headers=auth, json={"kind": "detailed", "accept_missing_prices": True})
    assert r2.status_code == 200, r2.text
    oid2 = int(r2.headers["X-Offer-Id"])
    _owner_exec(update(Offer.__table__).where(Offer.__table__.c.id == oid2).values(issued_at=long_ago), tid)
    # stary wpis dziennika (25 miesięcy) i dawno wygasła sesja
    with SessionLocal() as db, use_tenant(db, tid):
        db.add(AuditLog(action="test_old", entity="system", detail={}, ts=datetime.now(timezone.utc) - timedelta(days=800)))
        db.commit()

    dry = run(dry_run=True)
    assert dry["offers"] >= 1 and dry["documents"] >= 1 and dry["audit_log"] >= 1
    with SessionLocal() as db, use_tenant(db, tid):
        assert db.get(Offer, oid) is not None  # próba nic nie usuwa

    res = run()
    assert res["offers"] >= 1 and res["versions"] >= 1 and res["files_deleted"] >= 1
    from app.storage import get_storage
    assert not get_storage().exists(key)
    with SessionLocal() as db, use_tenant(db, tid):
        assert db.get(Offer, oid) is None and db.get(Document, did) is None and db.get(ProjectVersion, vid) is None
        assert db.scalar(select(AuditLog).where(AuditLog.action == "test_old")) is None
        assert db.get(Offer, oid2) is not None  # klient bez wniosku – oferta zostaje


def test_retention_keeps_offers_within_period(client, auth):
    from app.retention import run

    c, p, pdf = _project_with_client(client, auth)
    client.post(f"/api/clients/{c['id']}/anonymize", headers=auth, json={"confirm_name": c["name"]})
    run()
    offers = [o for o in client.get("/api/offers", headers=auth).json() if o["project_id"] == p["id"]]
    assert len(offers) == 1  # świeża oferta – zatrzymana
    assert client.get(f"/api/offers/{offers[0]['id']}/pdf", headers=auth).content == pdf
