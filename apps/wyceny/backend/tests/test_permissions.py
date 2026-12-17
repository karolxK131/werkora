"""Macierz uprawnień: każda trasa API × każda rola w firmie (etap 4, E4-05; D-03 a).

Lista tras pochodzi z OpenAPI – nowa trasa trafia do testu automatycznie. Osobna firma „D” z pełnym
zestawem danych, żeby operacje zapisu i usuwania nie dotykały danych innych testów.

* employee: trasa spoza permissions.EMPLOYEE_ROUTES → 403 (także każda nowa trasa); trasa z listy →
  odpowiedź bez żadnego pola z FORBIDDEN_KEYS (koszty, ceny zakupu, stawki, narzuty, marże);
* estimator: trasy wymagające „manage”/„owner” → 403, pozostałe nie 403;
* admin: tylko trasy „owner” → 403; owner: nic nie zwraca 403.
"""

from __future__ import annotations

import re
import uuid

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.main import app
from app.permissions import EMPLOYEE_ROUTES, FORBIDDEN_KEYS, MONTER_ROUTES
from tests.conftest import make_user
from tests.test_isolation_routes import OPS, PATH_KINDS, body_for, call

ROLE_ORDER = ("monter", "employee", "estimator", "admin", "owner")  # od nieniszczących do niszczących
SKIP_PATHS = {"/{path:path}", "/api/health", "/api/ready", "/api/auth/login",  # health/ready – publiczne, bez danych
              "/api/auth/logout", "/api/auth/logout-all"}  # wylogowanie kończy sesję – test_sessions.py


def _all_routes():
    """Wszystkie APIRoute aplikacji (także z routerów dołączonych przez include_router)."""
    from fastapi.routing import APIRoute

    out = []
    for r in app.router.routes:
        if isinstance(r, APIRoute):
            out.append(r)
        elif getattr(r, "original_router", None) is not None:
            out.extend(x for x in r.original_router.routes if isinstance(x, APIRoute))
    return out


def route_perm(method: str, path: str) -> str:
    """Uprawnienie zadeklarowane zależnością require(...) trasy; bez niej – „view”."""
    def walk(dep):
        for d in dep.dependencies:
            if getattr(d.call, "perm", None):
                yield d.call.perm
            yield from walk(d)

    for rt in _all_routes():
        if rt.path == path and method in rt.methods:
            perms = list(walk(rt.dependant))
            return perms[0] if perms else "view"
    raise AssertionError(f"Nie znaleziono trasy {method} {path}")


@pytest.fixture(scope="module")
def firm(client):
    from app.auth import hash_password
    from app.models import (Assembly, EstimateItem, ItemComponent, LaborNorm, LaborTrade, Material, MaterialCategory,
                            Project, ProjectSection, ProjectTemplate, User)
    from app.seed import seed_demo
    from app.tenancy import use_tenant
    from app.tenants import create_tenant

    with SessionLocal() as db:
        o = User(email="wlasciciel-d@example.com", name="Właściciel D", role="admin",
                 password_hash=hash_password("Haslo-Firmy-D-1"))
        db.add(o)
        db.flush()
        t = create_tenant(db, "Firma D (uprawnienia)", o, examples=True)
        with use_tenant(db, t.id):
            seed_demo(db, o)
        db.commit()
        tid = t.id
    r = client.post("/api/auth/login", data={"username": "wlasciciel-d@example.com", "password": "Haslo-Firmy-D-1"})
    ho = {"Authorization": f"Bearer {r.json()['access_token']}"}
    heads = {"owner": ho}
    for api_role, role in (("admin", "admin"), ("estimator", "estimator"), ("viewer", "employee"), ("monter", "monter")):
        heads[role] = make_user(client, ho, f"{role}-d@example.com", api_role)
    client.post("/api/clients", headers=ho, json={"name": "Klient D"})
    client.post("/api/suppliers", headers=ho, json={"name": "Dostawca D"})
    with SessionLocal() as db, use_tenant(db, tid):
        first = lambda cls, *w: db.scalars(select(cls).where(*w).order_by(cls.id)).first().id  # noqa: E731
        from app.models import Client, Supplier
        pid = first(Project)
        # sprzęt z kosztem w zestawie – koszt nie może dotrzeć do employee przez /api/assemblies (pole unit_cost)
        from app.models import AssemblyEquipment
        db.add(AssemblyEquipment(assembly_id=first(Assembly), name="Podnośnik", unit="mg", quantity=1,
                                 unit_cost=123, currency="PLN"))
        db.commit()
    assert client.post(f"/api/projects/{pid}/versions", headers=ho, json={}).status_code == 200
    assert client.post(f"/api/projects/{pid}/offers", headers=ho, json={"accept_missing_prices": True}).status_code == 200
    r = client.post("/api/site-reports", headers=ho, json={"project_id": pid, "labor": [{"worker_name": "Monter", "hours": 8}]})
    assert r.status_code == 200, r.text
    site_report = r.json()["id"]
    with SessionLocal() as db, use_tenant(db, tid):
        from app.models import Offer, ProjectVersion
        ids = {"client": first(Client), "supplier": first(Supplier), "template": first(ProjectTemplate),
               "trade": first(LaborTrade), "material": first(Material), "norm": first(LaborNorm),
               "assembly": first(Assembly), "category": first(MaterialCategory), "project": pid,
               "section": first(ProjectSection, ProjectSection.project_id == pid), "item": first(EstimateItem),
               "component": first(ItemComponent), "version": first(ProjectVersion), "offer": first(Offer),
               "user": db.scalar(select(User.id).where(User.email == "estimator-d@example.com")),
               "site_report": site_report,
               "session": 0}  # cudza/nieistniejąca sesja → 404 dla każdej roli; własne sesje: test_security.py
    # Werkora: moduł Projektowanie – wszyscy z rolą w module (estimator i pracownik: projektant) i jeden plan
    from app.models import MemberModuleRole
    from app.platform import set_module

    with SessionLocal() as db, use_tenant(db, tid):
        set_module(db, tid, "PROJECTS", True)
        for email in ("estimator-d@example.com", "employee-d@example.com", "monter-d@example.com"):
            uid_ = db.scalar(select(User.id).where(User.email == email))
            db.add(MemberModuleRole(tenant_id=tid, user_id=uid_, module="PROJECTS", role="designer"))
        db.commit()
    from tests.test_werkora_plans import make_plan

    ids["plan"] = str(uuid.uuid4())
    r = client.put(f"/api/platform/plans/{ids['plan']}", headers={**ho, "Content-Type": "application/x-planer"},
                   params={"name": "Plan D", "base_revision": 0}, content=make_plan(b"plan"))
    assert r.status_code == 200, r.text
    return {"heads": heads, "ids": ids}


def _url(path, ids):
    url = path
    for p in re.findall(r"{(\w+)}", path):
        if p == "code":
            url = url.replace("{code}", "standard")
            continue
        if p == "fmt":
            url = url.replace("{fmt}", "csv")
            continue
        if p == "version" and "/assemblies/" in path:
            url = url.replace("{version}", "1")
            continue
        kind = next(k for (prefix, name), k in PATH_KINDS.items() if path.startswith(prefix) and name == p)
        url = url.replace("{" + p + "}", str(ids[kind]))
    if url.endswith("/compare"):
        url += f"?a={ids['version']}&b={ids['version']}"
    return url


def _keys(o):
    if isinstance(o, dict):
        for k, v in o.items():
            yield k
            yield from _keys(v)
    elif isinstance(o, list):
        for v in o:
            yield from _keys(v)


def test_employee_sees_project_quantities_and_sale_prices_but_no_costs(client, firm):
    """Przed macierzą (która usuwa dane firmy D)."""
    h, pid = firm["heads"]["employee"], firm["ids"]["project"]
    p = client.get(f"/api/projects/{pid}", headers=h).json()
    item = p["sections"][0]["items"][0]
    assert {"name", "quantity", "unit"} <= item.keys()
    assert "unit_cost" not in str(p) and "margin" not in str(p) and "surcharges" not in p
    calc = p["calculation"]
    assert {"net", "vat", "gross", "labor_hours"} <= calc.keys() and "direct_cost" not in calc
    assert calc["sections"][0]["items"][0]["unit_price"]  # cena sprzedaży z oferty – dozwolona (U-4)
    row = next(r for r in client.get("/api/projects", headers=h).json() if r["id"] == pid)
    assert "total_gross" in row and "total_net" not in row and "total_margin" not in row  # Karol 17.12: tylko brutto
    full = client.get(f"/api/projects/{pid}", headers=firm["heads"]["estimator"]).json()
    assert full["calculation"]["net"] == calc["net"] and "margin" in full["calculation"]
    for url in (f"/api/projects/{pid}/export/xlsx", f"/api/projects/{pid}/compare?a=1&b=1",
                f"/api/versions/{firm['ids']['version']}", "/api/materials/export/csv", "/api/labor-trades",
                "/api/suppliers", "/api/surcharge-presets", f"/api/assemblies/{firm['ids']['assembly']}/preview"):
        assert client.get(url, headers=h).status_code == 403, url
    assert client.get(f"/api/offers/{firm['ids']['offer']}/pdf?reveal_breakdown=true", headers=h).status_code == 403
    assert client.get(f"/api/offers/{firm['ids']['offer']}/pdf", headers=h).status_code == 200


CASES = [(role, m, p, op) for role in ROLE_ORDER for m, p, op in OPS if p not in SKIP_PATHS]


@pytest.mark.parametrize("role,method,path,op", [pytest.param(*c, id=f"{c[0]} {c[1]} {c[2]}") for c in CASES])
def test_route_x_role(client, firm, role, method, path, op):
    perm = route_perm(method, path)
    ct, body = body_for(op, method, path)
    if path == "/api/session/tenant":
        body = {"tenant_id": str(uuid.uuid4())}
    r = call(client, method, _url(path, firm["ids"]), firm["heads"][role], ct, body)
    if role in ("employee", "monter"):
        allowed_routes = EMPLOYEE_ROUTES if role == "employee" else MONTER_ROUTES
        if (method, path) not in allowed_routes:
            assert r.status_code == 403, f"{role} {method} {path}: {r.status_code} {r.text[:200]}"
            return
        assert r.status_code != 403 or path == "/api/session/tenant", f"{method} {path}: {r.text[:200]}"
        if r.status_code == 200 and r.headers.get("content-type", "").startswith("application/json"):
            leaked = FORBIDDEN_KEYS & set(_keys(r.json()))
            assert not leaked, f"{role} {method} {path} dostaje pola kosztowe: {sorted(leaked)}"
        return
    denied = {"estimator": {"manage", "owner"}, "admin": {"owner"}, "owner": set()}[role]
    if perm in denied:
        assert r.status_code == 403, f"{role} {method} {path} (wymaga {perm}): {r.status_code}"
    else:
        assert r.status_code != 403 or path == "/api/session/tenant", \
            f"{role} {method} {path} (wymaga {perm}): 403 {r.text[:200]}"


def test_every_employee_route_exists():
    paths = {(m, p) for m, p, _ in OPS}
    assert set(EMPLOYEE_ROUTES) <= paths, set(EMPLOYEE_ROUTES) - paths
    assert set(MONTER_ROUTES) <= paths, set(MONTER_ROUTES) - paths
    assert set(MONTER_ROUTES) <= set(EMPLOYEE_ROUTES) | {("GET", "/api/site-reports/form")}  # monter nie ma więcej niż pracownik


# ---------------- monter (D-W6) i pracownik bez kwot (1.2) ----------------

MONTER_OK = {("GET", "/api/site-reports/form"), ("GET", "/api/site-reports/mine"), ("GET", "/api/auth/me"),
             ("GET", "/api/platform/me"), ("GET", "/api/materials"), ("GET", "/api/app-config")}


def test_monter_has_only_site_report_access(client, auth):
    from app.permissions import MONTER_ROUTES

    assert ("GET", "/api/offers") not in MONTER_ROUTES and ("GET", "/api/dashboard") not in MONTER_ROUTES
    h = make_user(client, auth, "monter-d6@example.com", "monter")
    me = client.get("/api/auth/me", headers=h).json()
    assert me["tenant_role"] == "monter"
    pm = client.get("/api/platform/me", headers=h).json()
    assert [(m["code"], m["role"]) for m in pm["modules"]] == [("ESTIMATE", "monter")]
    # zabronione: oferty, panel, projekty, klienci, materiały z cenami, koszty, realizacja, ustawienia firmy
    for url in ("/api/offers", "/api/dashboard", "/api/projects", "/api/clients", "/api/labor-trades",
                "/api/suppliers", "/api/settings/company", "/api/site-reports", "/api/site-reports/summary",
                "/api/assemblies", "/api/templates", "/api/auth/users", "/api/platform/members"):
        assert client.get(url, headers=h).status_code == 403, url
    # dozwolone: formularz raportu (bez klientów i kwot), wysłanie raportu, własne raporty
    form = client.get("/api/site-reports/form", headers=h)
    assert form.status_code == 200
    site = form.json()["sites"][0]
    assert set(site) <= {"id", "number", "name", "address", "status"} and "client_name" not in site
    assert not FORBIDDEN_KEYS & set(_keys(form.json()))
    r = client.post("/api/site-reports", headers=h, json={"project_id": site["id"], "note": "monter",
                                                           "labor": [{"worker_name": "Monter", "hours": 2}]})
    assert r.status_code == 200, r.text
    mine = client.get("/api/site-reports/mine", headers=h).json()
    assert any(x["id"] == r.json()["id"] for x in mine)
    mats = client.get("/api/materials?limit=5", headers=h)
    assert mats.status_code == 200 and not FORBIDDEN_KEYS & set(_keys(mats.json()))


def test_boss_can_give_and_change_to_monter_role(client, auth):
    h = make_user(client, auth, "monter-zmiana@example.com", "none")  # bez Wycen (np. tylko Czas pracy)
    assert client.get("/api/offers", headers=h).status_code == 403
    uid = next(u["id"] for u in client.get("/api/auth/users", headers=auth).json() if u["email"] == "monter-zmiana@example.com")
    r = client.put(f"/api/auth/users/{uid}", headers=auth, json={"email": "monter-zmiana@example.com", "name": "M",
                                                                 "role": "monter", "active": True})
    assert r.status_code == 200 and r.json()["tenant_role"] == "monter"
    members = client.get("/api/platform/members", headers=auth).json()["members"]
    assert next(m for m in members if m["user_id"] == uid)["modules"]["ESTIMATE"] == "monter"
    r2 = client.post("/api/auth/login", data={"username": "monter-zmiana@example.com", "password": "Moje-Haslo-2026"})
    assert r2.status_code == 200
    h2 = {"Authorization": f"Bearer {r2.json()['access_token']}"}
    assert client.get("/api/site-reports/form", headers=h2).status_code == 200
    assert client.get("/api/offers", headers=h2).status_code == 403


def test_employee_offers_and_dashboard_have_no_amounts(client, auth, viewer):
    offers = client.get("/api/offers", headers=viewer)
    assert offers.status_code == 200
    dash = client.get("/api/dashboard", headers=viewer)
    assert dash.status_code == 200
    amount_keys = {"net", "gross", "offers_value", "accepted_value", "value", "total_net"}
    assert not amount_keys & set(_keys(offers.json())), "oferty pracownika bez kwot"
    assert not amount_keys & set(_keys(dash.json())), "panel pracownika bez kwot"
    full = client.get("/api/dashboard", headers=auth).json()
    assert "offers_value" in full and "accepted_value" in full  # szef nadal widzi
