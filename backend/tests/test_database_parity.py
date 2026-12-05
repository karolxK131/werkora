"""Zachowanie wspólne dla SQLite i PostgreSQL (etap 2, E2-01/E2-02). Uruchamiane na obu bazach w CI."""

from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import EstimateItem, Offer, ProjectSection


def test_search_polish_letters_case_insensitive(client, auth):
    r = client.post("/api/materials", headers=auth, json={"code": "PL-ŁĄCZ-1", "name": "Łącznik schodowy ŻÓŁTY"})
    assert r.status_code == 200, r.text
    for q in ("łącznik", "ŁĄCZNIK", "żółty", "łącz-1"):
        items = client.get("/api/materials", headers=auth, params={"q": q}).json()["items"]
        assert any(m["code"] == "PL-ŁĄCZ-1" for m in items), q


def test_check_constraint_rejects_negative_quantity(db):
    sec = db.scalar(select(ProjectSection).limit(1))
    db.add(EstimateItem(section_id=sec.id, name="ujemna", quantity=Decimal("-1")))
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_offer_number_unique(db):
    from app.models import Project
    from app.services.versions import create_version
    p = db.scalar(select(Project).limit(1))
    v = create_version(db, p, "test unikalności numeru oferty", None)
    for _ in range(2):
        db.add(Offer(project_id=p.id, version_id=v.id, number=f"{p.number}/OTEST", kind="simple",
                     currency="PLN", net=Decimal("1"), gross=Decimal("1.23")))
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()
