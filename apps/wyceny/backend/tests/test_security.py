"""Etap 7a: nagłówki bezpieczeństwa i dokumentacja API (E7-03), limity (E7-02)."""
from app.http_security import HEADERS
from app.main import api_docs_options


def test_security_headers_on_api_and_spa(client):
    for path in ("/api/health", "/"):
        r = client.get(path)
        for k, v in HEADERS.items():
            assert r.headers.get(k) == v, (path, k)
    csp = HEADERS["Content-Security-Policy"]
    assert "script-src 'self';" in csp and "unsafe-eval" not in csp
    assert "frame-ancestors 'none'" in csp


def test_api_responses_not_cached(client, auth):
    r = client.get("/api/projects", headers=auth)
    assert r.status_code == 200
    assert r.headers["Cache-Control"] == "no-store"


def test_api_docs_disabled_in_production():
    assert api_docs_options(True) == {"docs_url": None, "redoc_url": None, "openapi_url": None}
    assert api_docs_options(False) == {}


# --- E7-02 limity ---
import io  # noqa: E402
import zipfile  # noqa: E402

import pytest  # noqa: E402

from app.http_security import RateLimiter, limiter  # noqa: E402


def test_rate_limiter_window():
    rl = RateLimiter(window=60)
    assert all(rl.hit("k", 3, now=120.0) is None for _ in range(3))
    wait = rl.hit("k", 3, now=130.0)
    assert wait == 50
    assert rl.hit("k", 3, now=180.0) is None  # nowe okno
    assert rl.hit("x", 0) is None  # 0 = wyłączony


def _set(monkeypatch, module, **kw):
    import dataclasses

    monkeypatch.setattr(module, "_cfg" if module.__name__.endswith("http_security") else "cfg",
                        dataclasses.replace(getattr(module, "_cfg", None) or module.cfg, **kw))


@pytest.fixture()
def limits_on(monkeypatch):
    from app import http_security
    _set(monkeypatch, http_security, rate_limit_user=5, rate_limit_anon=3, rate_limit_heavy=2)
    limiter.reset()
    yield
    limiter.reset()


def test_rate_limit_anonymous_and_user(client, auth, limits_on):
    codes = [client.get("/api/offers").status_code for _ in range(4)]
    assert codes[:3] == [401, 401, 401] and codes[3] == 429
    r = client.get("/api/offers")
    assert r.status_code == 429 and int(r.headers["Retry-After"]) >= 1
    assert r.headers["Content-Security-Policy"]  # nagłówki także na 429
    # zalogowany ma własny licznik
    codes = [client.get("/api/projects", headers=auth).status_code for _ in range(6)]
    assert codes[:5] == [200] * 5 and codes[5] == 429
    # health/ready bez limitu
    assert client.get("/api/health").status_code == 200


def test_rate_limit_heavy(client, auth, limits_on, monkeypatch):
    from app import http_security
    _set(monkeypatch, http_security, rate_limit_user=100)
    codes = [client.get("/api/materials/export/csv", headers=auth).status_code for _ in range(3)]
    assert codes[:2] == [200, 200] and codes[2] == 429


def test_request_too_large(client, auth, monkeypatch):
    from app import http_security
    _set(monkeypatch, http_security, max_request_mb=1)
    r = client.post("/api/materials/import", headers={**auth, "Content-Length": str(30 * 1024 * 1024)},
                    content=b"x")
    assert r.status_code == 413
    assert http_security.HEAVY.match("/api/materials/import")


def test_import_size_and_rows(client, auth, monkeypatch):
    from app.routers import materials
    _set(monkeypatch, materials, import_max_mb=1)
    big = b"kod;nazwa\n" + b"A;" + b"x" * (1024 * 1024 + 10) + b"\n"
    r = client.post("/api/materials/import?dry_run=true", headers=auth,
                    files={"file": ("m.csv", big, "text/csv")})
    assert r.status_code == 413, r.text
    _set(monkeypatch, materials, import_max_rows=10)
    rows = "kod;nazwa\n" + "".join(f"K{i};Nazwa {i}\n" for i in range(11))
    r = client.post("/api/materials/import?dry_run=true", headers=auth,
                    files={"file": ("m.csv", rows.encode(), "text/csv")})
    assert r.status_code == 413 and "10 wierszy" in r.json()["detail"]


def test_import_xlsx_zip_bomb(client, auth):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/worksheets/sheet1.xml", b"0" * (300 * 1024 * 1024))
    data = buf.getvalue()
    assert len(data) < 2 * 1024 * 1024
    r = client.post("/api/materials/import?dry_run=true", headers=auth,
                    files={"file": ("bomba.xlsx", data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    assert r.status_code == 413, r.text


def test_spa_static_files_no_path_traversal(tmp_path):
    """E7-01: zbudowany frontend nie może wydać pliku spoza swojego katalogu (/..%2f..%2fetc/passwd)."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.main import install_spa

    dist = tmp_path / "web" / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>spa</html>")
    (dist / "robots.txt").write_text("User-agent: *")
    (tmp_path / "web" / "sekret.txt").write_text("TAJNE")
    app = FastAPI()
    install_spa(app, dist)
    c = TestClient(app)
    assert c.get("/robots.txt").text == "User-agent: *"
    assert c.get("/projekty/5").text == "<html>spa</html>"
    for path in ("/..%2fsekret.txt", "/%2e%2e/sekret.txt", "/%2e%2e%2fsekret.txt", "/..%2F..%2Fweb%2Fsekret.txt",
                 "/assets/..%2f..%2fsekret.txt"):
        r = c.get(path)
        assert "TAJNE" not in r.text, path
    assert c.get("/api").status_code == 404
    assert c.get("/api/nie-ma").status_code == 404


def test_downloads_and_exports_audited(client, auth, db):
    """E7-04a: pobranie oferty, eksport kosztorysu i cennika zapisują się w dzienniku z adresem i przeglądarką."""
    from sqlalchemy import select

    from app.models import AuditLog

    p = client.post("/api/projects", headers=auth, json={"name": "Dziennik", "start": "sections"}).json()
    client.post(f"/api/projects/{p['id']}/items", headers=auth,
                json={"section_id": p["sections"][0]["id"], "source_type": "manual", "name": "Gniazdo", "unit": "szt",
                      "quantity": "2", "unit_cost": "10", "labor_hours": "0.5"})
    r = client.post(f"/api/projects/{p['id']}/offers", headers=auth,
                    json={"kind": "detailed", "accept_missing_prices": True})
    oid = int(r.headers["X-Offer-Id"])
    ua = {**auth, "User-Agent": "Przegladarka-testowa/1.0"}
    assert client.get(f"/api/offers/{oid}/pdf", headers=ua).status_code == 200
    assert client.get(f"/api/projects/{p['id']}/export/xlsx", headers=ua).status_code == 200
    assert client.get("/api/materials/export/csv", headers=ua).status_code == 200
    db.expire_all()
    rows = {a.action: a for a in db.scalars(select(AuditLog).where(
        AuditLog.action.in_(["offer_download", "export_xlsx", "export_materials"])))}
    assert set(rows) == {"offer_download", "export_xlsx", "export_materials"}
    assert rows["offer_download"].entity_id == oid
    assert all(a.user_agent == "Przegladarka-testowa/1.0" and a.ip for a in rows.values())


def test_logo_content_must_match_type(client, auth):
    """E7-01: plik podpisany jako PNG/JPG musi nim być (np. HTML z nagłówkiem image/png jest odrzucany)."""
    fake = ("logo.png", b"<html><script>alert(1)</script></html>", "image/png")
    r = client.post("/api/settings/company/logo", headers=auth, files={"file": fake})
    assert r.status_code == 422
    import base64

    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
    r = client.post("/api/settings/company/logo", headers=auth, files={"file": ("logo.png", png, "image/png")})
    assert r.status_code == 200
    assert client.get("/api/settings/company/logo", headers=auth).headers["x-content-type-options"] == "nosniff"


def test_xlsx_parser_uses_defusedxml():
    """E7-01 (ASVS 1.5.1): openpyxl bez defusedxml nie chroni przed atakami XML – musi być zainstalowany."""
    import openpyxl.xml

    assert openpyxl.xml.DEFUSEDXML


def test_malformed_input_never_500(auth):
    """E7-06a (skan ZAP): znak NUL, zbyt długi tekst, identyfikator poza zakresem bazy, ogromne liczby –
    odpowiedź 4xx, nigdy 500 (na PostgreSQL wcześniej DataError → 500)."""
    from fastapi.testclient import TestClient

    from app.main import app

    c = TestClient(app, raise_server_exceptions=False)
    big = "7679302255232907669"
    cases = [
        ("GET", f"/api/materials/{big}", None), ("GET", f"/api/projects/{big}", None),
        ("GET", "/api/projects?q=a%00b", None), ("GET", "/api/assemblies?q=a%00b", None),
        ("GET", "/api/materials?limit=999999999999999999999", None), ("GET", "/api/offers?limit=-5", None),
        ("POST", "/api/clients", {"name": "a\x00b"}), ("POST", "/api/clients", {"name": "x" * 5000}),
        ("POST", "/api/clients", {"name": "ok", "email": "y" * 3000}),
        ("POST", "/api/projects", {"name": "a\x00"}), ("POST", "/api/projects", {"name": "p", "client_id": int(big)}),
        ("POST", "/api/templates", {"name": "a\x00", "sections": []}),
        ("POST", "/api/projects/1/switchboard-calculator", {"rows": 10**18, "modules_per_row": 10**18, "devices": []}),
        ("POST", "/api/projects/1/cable-calculator", {"route_length": "1", "runs": 10**18}),
    ]
    for m, u, b in cases:
        r = c.request(m, u, headers=auth, json=b)
        assert r.status_code < 500, (m, u, r.status_code, r.text[:200])


def test_concurrent_delete_gives_409_not_500(client, auth):
    """E7-06a: rekord usunięty przez równoległe żądanie między odczytem a zapisem (skan ZAP wielowątkowo)
    – 409 zamiast 500. Symulacja: usunięcie wiersza osobnym połączeniem w trakcie obsługi PUT."""
    from sqlalchemy import delete

    from app.db import SessionLocal
    from app.models import Client
    from app.routers import settings as S
    from app.tenancy import use_tenant
    from fastapi.testclient import TestClient

    from app.main import app
    from tests.conftest import TENANT

    cid = client.post("/api/clients", headers=auth, json={"name": "Równoległy"}).json()["id"]
    real_audit = S.audit

    def audit_after_parallel_delete(db, user, *a, **kw):
        with SessionLocal() as other, use_tenant(other, TENANT["id"]):
            other.execute(delete(Client).where(Client.id == cid))
            other.commit()
        return real_audit(db, user, *a, **kw)

    S.audit = audit_after_parallel_delete
    try:
        r = TestClient(app, raise_server_exceptions=False).put(f"/api/clients/{cid}", headers=auth,
                                                                json={"name": "Nowa"})
    finally:
        S.audit = real_audit
    assert r.status_code == 409, (r.status_code, r.text)
