"""Daty z offsetem UTC (E1-08, M-05)."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models import AuditLog, Project


def _aware(s: str) -> datetime:
    d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    assert d.tzinfo is not None and d.utcoffset() == timedelta(0), s
    return d


def test_api_returns_utc_offsets(client, auth):
    p = client.get("/api/projects", headers=auth).json()
    rows = p["items"] if isinstance(p, dict) else p
    assert rows
    for r in rows[:3]:
        d = _aware(r["updated_at"])
        assert abs(datetime.now(timezone.utc) - d) < timedelta(days=1)
    for a in client.get("/api/admin/audit?limit=5", headers=auth).json():
        _aware(a["ts"])
    for r in client.get("/api/dashboard", headers=auth).json()["recent_projects"]:
        _aware(r["updated_at"])


def test_db_roundtrip_converts_to_utc(db):
    p = db.scalar(select(Project).limit(1))
    warsaw = timezone(timedelta(hours=1))
    p.deleted_at = datetime(2026, 12, 5, 15, 0, tzinfo=warsaw)
    db.commit()
    db.expire_all()
    p = db.get(Project, p.id)
    assert p.deleted_at == datetime(2026, 12, 5, 14, 0, tzinfo=timezone.utc)
    assert p.deleted_at.tzinfo is not None
    p.deleted_at = None
    db.commit()
    assert db.scalar(select(AuditLog).limit(1)).ts.tzinfo is not None
