"""Przegląd bezpieczeństwa (etap 9): nagłówki i brak dostępu bez logowania do każdej trasy API."""

import re

from app.main import app

PUBLIC = {"/api/health", "/api/v1/auth/login"}


def _sample(name: str) -> str:
    if "month" in name:
        return "2026-10"
    if "week" in name:
        return "2026-10-19"
    return "1"


def test_security_headers(client):
    h = client.get("/api/health").headers
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in h["content-security-policy"]
    assert "script-src 'self';" in h["content-security-policy"]
    assert h["permissions-policy"].startswith("camera=()")


def test_every_api_route_requires_login(client):
    """Każda trasa z OpenAPI (poza logowaniem i health) bez sesji zwraca 401/403 – także nowe trasy w przyszłości."""
    checked = 0
    for path, ops in app.openapi()["paths"].items():
        if path in PUBLIC:
            continue
        url = re.sub(r"\{([^}]+)\}", lambda m: _sample(m.group(1)), path)
        for method in ops:
            resp = client.request(method.upper(), url, json={})
            assert resp.status_code in (401, 403), f"{method.upper()} {path} → {resp.status_code}"
            checked += 1
    assert checked >= 100
