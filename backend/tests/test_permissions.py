"""Uprawnienia: każda trasa deklaruje dostęp, a macierz trasa × rola zgadza się z permissions.PERMISSIONS.

Nowa trasa bez `require(...)` (lub `current_user` / `current_session` dla tras konta) nie przejdzie
testu – zasada „domyślnie odmowa”.
"""

import re

import pytest
from fastapi.routing import APIRoute

from app.core.permissions import PERMISSIONS, ROLES
from app.main import app
from tests.conftest import role_headers

PUBLIC = {("POST", "/api/v1/auth/login"), ("GET", "/api/health")}
ACCOUNT_DEPS = {"current_user", "current_session"}  # trasy własnego konta (każda zalogowana osoba)


def _deps(dependant):
    for d in dependant.dependencies:
        yield d.call
        yield from _deps(d)


def _all_routes(routes):
    """Trasy aplikacji, także z dołączonych routerów (FastAPI dołącza je leniwie)."""
    for r in routes:
        if hasattr(r, "original_router"):
            yield from _all_routes(r.original_router.routes)
        else:
            yield r


def api_routes():
    for r in _all_routes(app.routes):
        if isinstance(r, APIRoute) and r.path.startswith("/api/"):
            for m in r.methods - {"HEAD", "OPTIONS"}:
                perm = next((getattr(c, "perm", None) for c in _deps(r.dependant) if getattr(c, "perm", None)), None)
                account = any(getattr(c, "__name__", "") in ACCOUNT_DEPS for c in _deps(r.dependant))
                yield m, r.path, perm, account


def test_routes_found():
    assert len(list(api_routes())) >= 15


def test_every_route_declares_access():
    missing = [(m, p) for m, p, perm, acc in api_routes() if (m, p) not in PUBLIC and not perm and not acc]
    assert not missing, f"Trasy bez deklaracji uprawnień: {missing}"


CASES = [(m, p, perm) for m, p, perm, _ in api_routes() if perm]


@pytest.mark.parametrize("method,path,perm", CASES, ids=[f"{m} {p}" for m, p, _ in CASES])
def test_route_role_matrix(client, method, path, perm):
    url = re.sub(r"\{[^}]+\}", "999999", path)
    if "holidays" in path:
        url += "?year=2026"
    for role in ROLES:
        r = client.request(method, url, headers=role_headers(client, role), json={})
        if role in PERMISSIONS[perm]:
            assert r.status_code != 403, f"{role} powinien mieć dostęp do {method} {path}: {r.text}"
        else:
            assert r.status_code == 403, f"{role} NIE powinien mieć dostępu do {method} {path} ({r.status_code})"


def test_unauthenticated_gets_401(client):
    for m, p, _perm, _acc in api_routes():
        if (m, p) in PUBLIC:
            continue
        r = client.request(m, re.sub(r"\{[^}]+\}", "1", p), json={})
        assert r.status_code == 401, f"{m} {p} bez logowania: {r.status_code}"


def test_pay_only_owner():
    """Decyzja Karola D-06: stawki i kwoty kosztów widzi wyłącznie szef."""
    for perm in ("pay.view", "pay.manage", "cost.view"):
        assert PERMISSIONS[perm] == frozenset({"OWNER"})
