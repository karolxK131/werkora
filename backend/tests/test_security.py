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
