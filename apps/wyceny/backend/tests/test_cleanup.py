"""Porządki (E1-15): GET bez zapisu (M-16), „Nowy z projektu” = te same ustawienia co „Duplikuj” (L-05)."""

from decimal import Decimal as D

from sqlalchemy import event, select

from app.db import engine
from app.models import Project

SETTINGS = ("vat_rate", "surcharges", "level_factors", "condition_factors", "default_level", "crew_size",
            "hours_per_day", "productivity", "method", "payment_terms", "scope_description")


def _writes(fn):
    stmts = []

    def on(conn, cursor, statement, *a):
        if statement.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE")):
            stmts.append(statement)

    event.listen(engine, "before_cursor_execute", on)
    try:
        fn()
    finally:
        event.remove(engine, "before_cursor_execute", on)
    return stmts


def test_get_requests_do_not_write(client, auth, db):
    pid = db.scalar(select(Project.id).where(Project.is_demo.is_(True)))
    for url in (f"/api/projects/{pid}", f"/api/projects/{pid}/variants", "/api/settings/company", "/api/projects",
                "/api/dashboard", f"/api/projects/{pid}/history", "/api/assemblies/1/preview"):
        w = _writes(lambda: client.get(url, headers=auth))
        assert w == [], (url, w)


def test_new_from_project_copies_settings_like_duplicate(client, auth, db):
    src_id = db.scalar(select(Project.id).where(Project.is_demo.is_(True)))
    r = client.patch(f"/api/projects/{src_id}", headers=auth, json={"crew_size": 3, "productivity": "0.9"})
    assert r.status_code == 200
    src = client.get(f"/api/projects/{src_id}", headers=auth).json()
    new = client.post("/api/projects", headers=auth, json={"name": "Z projektu", "start": "project",
                                                           "source_project_id": src_id}).json()
    dup = client.post(f"/api/projects/{src_id}/duplicate", headers=auth, json={}).json()
    for k in SETTINGS:
        assert new[k] == src[k] == dup[k], k
    assert D(new["calculation"]["net"]) == D(src["calculation"]["net"]) == D(dup["calculation"]["net"])
    client.patch(f"/api/projects/{src_id}", headers=auth, json={"crew_size": 2, "productivity": "1"})
