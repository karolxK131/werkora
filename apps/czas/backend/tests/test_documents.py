"""Dokumenty pracownika (DP1–DP7): uprawnienia, umowy tylko szef, pliki, terminy i przypomnienia."""

from datetime import date, timedelta

import pytest

from app.core.audit import AuditLog
from app.core.config import settings
from app.core.db import SessionLocal
from app.files.models import StoredFile
from tests.conftest import role_headers
from tests.test_projects import START, _link, _uid

PDF = b"%PDF-1.4\n%test\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20


@pytest.fixture
def s(client, owner):
    t = {"valid_from": str(START), "contract_type": "UOP", "manager_user_id": _uid("manager@firma.pl")}
    emp = client.post("/api/v1/employees", headers=owner, json={
        "first_name": "Jan", "last_name": "Testowy", "cooperation_start": str(START), "terms": t}).json()["id"]
    _link("employee@firma.pl", emp)
    return {"emp": emp, "o": owner, "a": role_headers(client, "ADMIN"), "acc": role_headers(client, "ACCOUNTANT"),
            "m": role_headers(client, "MANAGER"), "e": role_headers(client, "EMPLOYEE")}


def _add(client, s, h=None, category="medical", title="Badania okresowe", file=("badania.pdf", PDF), **kw):
    data = {"category": category, "title": title, **{k: str(v) for k, v in kw.items()}}
    files = {"file": (file[0], file[1], "application/octet-stream")} if file else None
    return client.post(f"/api/v1/employees/{s['emp']}/documents", headers=h or s["a"], data=data, files=files)


def test_add_list_download_and_audit(client, s):
    r = _add(client, s, issued_on="2026-01-10", valid_until="2028-01-10")
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["has_file"] and d["file_name"] == "badania.pdf" and d["validity"] == "valid" and d["can_edit"]
    assert [x["id"] for x in client.get(f"/api/v1/employees/{s['emp']}/documents", headers=s["acc"]).json()] == [
        d["id"]]
    dl = client.get(f"/api/v1/documents/{d['id']}/download", headers=s["acc"])
    assert dl.status_code == 200 and dl.content == PDF and dl.headers["content-type"] == "application/pdf"
    assert dl.headers["content-disposition"].startswith("attachment;")
    # pracownik widzi i pobiera swoje
    assert [x["id"] for x in client.get("/api/v1/me/documents", headers=s["e"]).json()] == [d["id"]]
    assert client.get(f"/api/v1/documents/{d['id']}/download", headers=s["e"]).status_code == 200
    with SessionLocal() as db:
        actions = [a.action for a in db.query(AuditLog).filter_by(entity="employee_document").all()]
    assert actions == ["create", "download", "download"]


def test_record_without_file_then_attach_and_replace(client, s):
    d = _add(client, s, category="bhp", title="Szkolenie okresowe BHP", file=None).json()
    assert d["has_file"] is False
    r = client.post(f"/api/v1/documents/{d['id']}/file", headers=s["a"],
                    files={"file": ("skan.png", PNG, "image/png")})
    assert r.status_code == 200 and r.json()["file_name"] == "skan.png"
    r = client.post(f"/api/v1/documents/{d['id']}/file", headers=s["a"],
                    files={"file": ("skan2.pdf", PDF, "application/pdf")})
    assert r.json()["file_name"] == "skan2.pdf"
    with SessionLocal() as db:
        keys = [f.storage_key for f in db.query(StoredFile).all()]
    assert len(keys) == 1 and (settings.files_dir / keys[0]).is_file()       # stary plik usunięty


def test_file_validation(client, s):
    assert _add(client, s, file=("wirus.exe", b"MZ....")).status_code == 422
    assert _add(client, s, file=("udaje.pdf", b"<html>")).status_code == 422          # zawartość ≠ typ
    big = b"%PDF-" + b"0" * (settings.max_upload_mb * 1024 * 1024)
    assert _add(client, s, file=("duzy.pdf", big)).status_code == 413
    assert _add(client, s, title="  ").status_code == 422
    assert _add(client, s, issued_on="2026-05-01", valid_until="2026-04-01").status_code == 422


def test_contracts_only_owner(client, s):
    assert _add(client, s, category="contract", title="Umowa o pracę").status_code == 403
    c = _add(client, s, h=s["o"], category="contract", title="Umowa o pracę").json()
    assert [x["category"] for x in client.get(f"/api/v1/employees/{s['emp']}/documents", headers=s["a"]).json()] == []
    assert client.get(f"/api/v1/documents/{c['id']}/download", headers=s["acc"]).status_code == 404
    assert client.delete(f"/api/v1/documents/{c['id']}", headers=s["a"]).status_code == 404
    assert client.get(f"/api/v1/documents/{c['id']}/download", headers=s["e"]).status_code == 200   # własna umowa
    codes = [x["code"] for x in client.get("/api/v1/documents/categories", headers=s["a"]).json()]
    assert "contract" not in codes and "medical" in codes


def test_manager_and_others_have_no_access(client, s):
    d = _add(client, s).json()
    assert client.get(f"/api/v1/employees/{s['emp']}/documents", headers=s["m"]).status_code == 403
    assert client.get(f"/api/v1/documents/{d['id']}/download", headers=s["m"]).status_code == 404
    assert client.get("/api/v1/documents/expiring", headers=s["e"]).status_code == 403
    assert _add(client, s, h=s["e"]).status_code == 403


def test_manager_sees_team_medical_and_bhp_deadlines_only(client, s):
    soon = (date.today() + timedelta(days=7)).isoformat()
    _add(client, s, title="Badania okresowe", valid_until=soon)
    _add(client, s, category="bhp", title="BHP", file=None, valid_until=soon)
    _add(client, s, category="qualification", title="SEP E", valid_until=soon)
    rows = client.get("/api/v1/documents/expiring", headers=s["m"]).json()
    assert sorted(x["title"] for x in rows) == ["BHP", "Badania okresowe"]
    assert all(not x["has_file"] and x["file_name"] is None and not x["can_edit"] for x in rows)
    rem = [r for r in client.get("/api/v1/me/reminders", headers=s["m"]).json() if r["kind"] == "documents_expiring"]
    assert rem and rem[0]["message"].startswith("Badania i BHP zespołu: po terminie 0, kończące się w 30 dni 2")
    # kierownik spoza zespołu nie widzi nic
    other = client.post("/api/v1/employees", headers=s["o"], json={
        "first_name": "Ewa", "last_name": "Inna", "cooperation_start": str(START),
        "terms": {"valid_from": str(START), "contract_type": "UOP"}}).json()["id"]
    client.post(f"/api/v1/employees/{other}/documents", headers=s["a"],
                data={"category": "medical", "title": "Badania Ewy", "valid_until": soon})
    assert "Badania Ewy" not in [x["title"] for x in client.get("/api/v1/documents/expiring", headers=s["m"]).json()]


def test_update_and_delete_removes_file(client, s):
    d = _add(client, s).json()
    r = client.put(f"/api/v1/documents/{d['id']}", headers=s["a"], json={
        "category": "medical", "title": "Badania wstępne", "valid_until": "2027-03-01"})
    assert r.status_code == 200 and r.json()["title"] == "Badania wstępne"
    with SessionLocal() as db:
        key = db.query(StoredFile).one().storage_key
    assert client.delete(f"/api/v1/documents/{d['id']}", headers=s["a"]).status_code == 204
    assert not (settings.files_dir / key).exists()
    with SessionLocal() as db:
        assert db.query(StoredFile).count() == 0


def test_expiring_uses_latest_document_and_reminders(client, s):
    today = date.today()
    old = (today - timedelta(days=200)).isoformat()
    _add(client, s, title="Badania 2024", issued_on=old, valid_until=(today - timedelta(days=5)).isoformat())
    bhp = _add(client, s, category="bhp", title="BHP okresowe", file=None,
               valid_until=(today + timedelta(days=10)).isoformat()).json()
    _add(client, s, category="qualification", title="SEP E", file=None,
         valid_until=(today + timedelta(days=300)).isoformat())
    rows = client.get("/api/v1/documents/expiring", headers=s["acc"]).json()
    assert [(x["title"], x["validity"]) for x in rows] == [("Badania 2024", "expired"), ("BHP okresowe", "expiring")]
    rem = {r["kind"]: r for r in client.get("/api/v1/me/reminders", headers=s["acc"]).json()}
    assert "po terminie 1" in rem["documents_expiring"]["message"] and rem["documents_expiring"]["level"] == "error"
    own = [r["message"] for r in client.get("/api/v1/me/reminders", headers=s["e"]).json()
           if r["kind"] == "document_own"]
    assert len(own) == 2
    # nowe badania zastępują stare – przypomnienie znika (DP3)
    _add(client, s, title="Badania 2026", valid_until=(today + timedelta(days=700)).isoformat())
    rows = client.get("/api/v1/documents/expiring", headers=s["acc"]).json()
    assert [x["id"] for x in rows] == [bhp["id"]]
    assert client.get("/api/v1/documents/expiring?days=0", headers=s["acc"]).json() == []
