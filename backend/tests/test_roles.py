"""Uprawnienia ról (E1-06, H-02)."""

from sqlalchemy import select

from app.models import Project


def _offer(client, auth, db):
    pid = db.scalar(select(Project.id).where(Project.is_demo.is_(True)))
    r = client.post(f"/api/projects/{pid}/offers", headers=auth, json={"kind": "simple"})
    assert r.status_code == 200, r.text
    return int(r.headers["X-Offer-Id"])


def test_viewer_cannot_reveal_cost_breakdown(client, auth, viewer, db):
    oid = _offer(client, auth, db)
    assert client.get(f"/api/offers/{oid}/pdf", headers=viewer).status_code == 200
    r = client.get(f"/api/offers/{oid}/pdf?reveal_breakdown=true", headers=viewer)
    assert r.status_code == 403
    assert client.get(f"/api/offers/{oid}/pdf?reveal_breakdown=true", headers=auth).status_code == 200
