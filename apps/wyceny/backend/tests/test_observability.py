"""Logi, gotowość i monitoring błędów (etap 6a, E6-04a)."""

from __future__ import annotations

import json
import logging

import pytest

from app.observability import JsonFormatter, scrub_event


def test_ready_checks_db_schema_and_storage(client):
    r = client.get("/api/ready")
    assert r.status_code == 200, r.text
    assert r.json() == {"ok": True, "db": True, "schema": r.json()["schema"], "storage": True}
    assert r.headers["X-Request-ID"]


def test_ready_is_503_when_storage_or_db_fails(client, monkeypatch):
    from app import main, storage

    class Broken:
        def ping(self):
            raise OSError("magazyn niedostępny")

    monkeypatch.setattr(storage, "get_storage", lambda: Broken())
    r = client.get("/api/ready")
    assert r.status_code == 503 and r.json()["storage"] is False

    monkeypatch.setattr(main, "_db_and_schema", lambda: (False, "error", False))
    r = client.get("/api/ready")
    assert r.status_code == 503 and r.json()["db"] is False
    assert client.get("/api/health").status_code == 503


def test_request_id_is_echoed_only_when_safe(client):
    assert client.get("/api/health", headers={"X-Request-ID": "abc-123"}).headers["X-Request-ID"] == "abc-123"
    bad = "a" * 80 + "<script>"
    rid = client.get("/api/health", headers={"X-Request-ID": bad}).headers["X-Request-ID"]
    assert rid != bad and len(rid) == 32


def test_access_log_has_no_query_string(client, caplog):
    # alembic (fileConfig w testach migracji) wyłącza istniejące loggery – w aplikacji migracje to osobny proces
    logging.getLogger("wyceny.access").disabled = False
    with caplog.at_level(logging.INFO, logger="wyceny.access"):
        client.get("/api/clients?q=Jan%20Kowalski", headers={"X-Request-ID": "t1"})
    rec = next(r for r in caplog.records if r.name == "wyceny.access")
    line = JsonFormatter().format(rec)
    data = json.loads(line)
    assert data["path"] == "/api/clients" and "Kowalski" not in line and data["status"] in (200, 401)


def test_sentry_event_is_scrubbed():
    ev = {
        "user": {"id": 7, "email": "jan@firma.pl", "ip_address": "1.2.3.4"},
        "request": {"method": "POST", "url": "https://app/api/clients?q=Kowalski", "data": {"name": "Jan Kowalski"},
                    "cookies": {"wyceny_session": "tajne"}, "query_string": "q=Kowalski",
                    "headers": {"Cookie": "wyceny_session=tajne", "X-CSRF-Token": "t", "Authorization": "Bearer x",
                                "User-Agent": "Mozilla"}},
        "breadcrumbs": {"values": [{"message": "SELECT ... 'Kowalski'"}]},
        "extra": {"body": "Jan"},
        "exception": {"values": [
            {"type": "IntegrityError", "module": "sqlalchemy.exc",
             "value": "duplicate key (name)=(Jan Kowalski)",
             "stacktrace": {"frames": [{"function": "f", "vars": {"client": "Jan Kowalski"}}]}},
            {"type": "ValueError", "module": "builtins", "value": "zła podstawa narzutu"},
        ]},
    }
    out = json.dumps(scrub_event(ev), ensure_ascii=False)
    for secret in ("jan@firma.pl", "1.2.3.4", "Kowalski", "tajne", "Bearer", "X-CSRF"):
        assert secret not in out, secret
    assert ev["user"] == {"id": 7}
    assert ev["request"]["headers"] == {"User-Agent": "Mozilla"}
    assert ev["exception"]["values"][1]["value"] == "zła podstawa narzutu"


def test_sentry_off_without_dsn_and_configured_privately_with_dsn(monkeypatch):
    import sentry_sdk

    from app import observability

    assert observability.init_sentry("", "test", "wyceny@x") is False
    captured = {}
    monkeypatch.setattr(sentry_sdk, "init", lambda **kw: captured.update(kw))
    assert observability.init_sentry("https://k@o1.ingest.de.sentry.io/1", "staging", "wyceny@x") is True
    dc = captured["data_collection"]
    assert dc["user_info"] is False and dc["http_bodies"] == [] and dc["stack_frame_variables"] is False
    assert dc["cookies"] == {"mode": "off"} and dc["database_query_data"] is False
    assert captured["max_breadcrumbs"] == 0 and captured["before_send"] is scrub_event
    monkeypatch.setattr(observability, "_sentry_on", False)


def test_newer_schema_refused_unless_allowed(monkeypatch):
    from app import main, migrate

    def newer():
        raise migrate.NewerSchemaError("nowsza")

    monkeypatch.setattr(migrate, "status", newer)
    assert main.check_schema() == "newer"
    monkeypatch.setattr(main, "engine", main.engine)
    db_ok, schema, ok = main._db_and_schema()
    assert schema == "newer" and ok is False
    import dataclasses

    monkeypatch.setattr(main, "cfg", dataclasses.replace(main.cfg, schema_allow_newer=True))
    assert main._db_and_schema()[2] is True


def test_documents_mirror_copies_missing_and_never_overwrites(tmp_path):
    from app.documents import mirror
    from app.storage import LocalStorage

    src, dst = LocalStorage(tmp_path / "a"), LocalStorage(tmp_path / "b")
    src.put("t1/offer/1.pdf", b"%PDF-1")
    src.put("t1/offer/2.pdf", b"%PDF-2")
    dst.put("t1/offer/1.pdf", b"%PDF-1")
    r = mirror(src, dst)
    assert (r["source"], r["copied"], r["present"], r["errors"]) == (2, 1, 1, [])
    assert dst.get("t1/offer/2.pdf") == b"%PDF-2"
    src.put("t1/offer/3.pdf", b"nowy")
    dst.put("t1/offer/3.pdf", b"inna tresc")  # kolizja – nie nadpisujemy, raportujemy
    r = mirror(src, dst)
    assert r["present"] == 3 and dst.get("t1/offer/3.pdf") == b"inna tresc"


@pytest.mark.parametrize("fmt", ["json", "text"])
def test_configure_logging_formats(fmt, capsys):
    from app.observability import configure_logging

    root = logging.getLogger()
    saved = root.handlers[:], root.level
    try:
        configure_logging(fmt)
        logging.getLogger("wyceny.x").info("komunikat %s", 1)
        out = capsys.readouterr().out.strip().splitlines()[-1]
        if fmt == "json":
            assert json.loads(out)["msg"] == "komunikat 1"
        else:
            assert "komunikat 1" in out
    finally:
        root.handlers[:], _ = saved[0], root.setLevel(saved[1])


def test_backup_watch_evaluation():
    from datetime import datetime, timedelta, timezone

    from app.ops import _seg, evaluate, last_base_backup

    now = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
    ok = {"archive_mode": "on", "last_archived_wal": "000000010000000000000010", "last_archived_time": now,
          "last_failed_time": None, "current_wal": "000000010000000000000011"}
    assert _seg("0000000100000001000000FF") == (1, 0x1FF)
    assert evaluate(ok, now - timedelta(hours=2), now) == []
    assert evaluate({**ok, "archive_mode": "off"}, now, now)
    failed = {**ok, "last_failed_time": now + timedelta(seconds=1)}
    assert any("nieudana" in p for p in evaluate(failed, now, now))
    behind = {**ok, "current_wal": "000000010000000000000015"}
    assert evaluate(behind, now, now, pending_since=now - timedelta(minutes=5)) == []
    assert any("WAL czeka" in p for p in evaluate(behind, now, now, pending_since=now - timedelta(minutes=20)))
    assert any("starsza" in p for p in evaluate(ok, now - timedelta(hours=30), now))
    assert any("brak informacji" in p for p in evaluate(ok, None, now))
    # po odtworzeniu do punktu w czasie zmienia się oś czasu – nie porównujemy segmentów różnych osi
    assert evaluate({**ok, "current_wal": "000000020000000000000030"}, now, now,
                    pending_since=now - timedelta(hours=1)) == []
    assert last_base_backup(__import__("pathlib").Path("/nie/istnieje")) is None
