"""Generowane testy izolacji firm dla WSZYSTKICH tras API (etap 3b, E3-06).

Lista tras pochodzi ze schematu OpenAPI aplikacji, więc nowa trasa automatycznie trafia do testów –
a trasa z parametrem, której test nie umie obsłużyć, kończy test błędem (zamiast zostać pominięta).

Scenariusz: firma A (firma testowa z danymi) i nowa firma C, której właściciel nie należy do A.
1. Trasy z identyfikatorem w ścieżce: właściciel C podaje identyfikatory obiektów A → 404.
2. Identyfikatory w treści żądania (np. assembly_id, client_id): C w swoim projekcie wskazuje obiekty A
   → odmowa (404/422), nigdy 2xx.
3. Trasy listujące / eksporty: odpowiedzi dla C nie zawierają znacznika danych A ani id firmy A.
4. Po wszystkich próbach suma kontrolna danych A jest taka sama jak przed (nic nie zmieniono ani nie usunięto).
Testy działają na SQLite, PostgreSQL i PostgreSQL z RLS pod rolą aplikacji (CI).
"""

from __future__ import annotations

import hashlib
import io
import re
import uuid
import zipfile

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.main import app
from tests.conftest import ADMIN, TENANT, make_user

MARKER = "ZNACZNIK-A-" + uuid.uuid4().hex[:8]
OPENAPI = app.openapi()
SCHEMAS = OPENAPI["components"]["schemas"]
OPS = [(m.upper(), path, op) for path, v in OPENAPI["paths"].items() for m, op in v.items()]

# Parametr ścieżki → rodzaj obiektu (zależnie od trasy: {cid} to klient albo składnik, {sid} sekcja albo dostawca).
PATH_KINDS = {
    ("/api/auth/users/", "uid"): "user", ("/api/platform/members/", "uid"): "user", ("/api/tenant/members/", "uid"): "user", ("/api/auth/sessions/", "sid"): "session", ("/api/labor-trades/", "tid"): "trade", ("/api/templates/", "tid"): "template",
    ("/api/clients/", "cid"): "client", ("/api/components/", "cid"): "component", ("/api/suppliers/", "sid"): "supplier",
    ("/api/sections/", "sid"): "section", ("/api/materials/", "mid"): "material", ("/api/labor-norms/", "nid"): "norm",
    ("/api/assemblies/", "aid"): "assembly", ("/api/platform/plans/", "uid"): "plan", ("/api/projects/", "pid"): "project", ("/api/items/", "iid"): "item",
    ("/api/versions/", "vid"): "version", ("/api/offers/", "oid"): "offer",
    ("/api/site-reports/", "rid"): "site_report",
}
# Trasy, w których parametr NIE jest identyfikatorem obiektu innej firmy (uzasadnienie przy każdej):
OWN_KEY_ROUTES = {
    ("PUT", "/api/difficulty-factors/{code}"): "kod współczynnika jest kluczem w obrębie WŁASNEJ firmy (upsert)",
    ("DELETE", "/api/difficulty-factors/{code}"): "kod współczynnika jest kluczem w obrębie WŁASNEJ firmy",
    ("GET", "/api/materials/export/{fmt}"): "format eksportu (csv/xlsx), nie obiekt – sprawdzany w teście list",
    ("PUT", "/api/platform/plans/{uid}"): "uid planu Projektowania jest kluczem w obrębie WŁASNEJ firmy (zapis tworzy "
                                          "plan firmy C, plan A bez zmian – test_werkora_plans i suma kontrolna A)",
    ("GET", "/api/assemblies/{aid}/versions/{version}"): "numer wersji w obrębie zestawu – zestaw innej firmy daje 404 przez {aid} (test_assembly_history)",
}
# Pola treści żądania wskazujące obiekty firmy → rodzaj obiektu.
BODY_KINDS = {
    "client_id": "client", "template_id": "template", "source_project_id": "project", "responsible_id": "user",
    "preferred_supplier_id": "supplier", "supplier_id": "supplier", "section_id": "section", "source_id": "assembly",
    "item_ids": "item", "target_project_id": "project", "material_id": "material", "labor_norm_id": "norm",
    "category_id": "category", "parent_id": "category", "ids": "section",
    "cable_material_id": "material", "conduit_material_id": "material", "tray_material_id": "material",
    "fixing_material_id": "material", "enclosure_material_id": "material", "cable_labor_norm_id": "norm",
    "route_labor_norm_id": "norm", "enclosure_labor_norm_id": "norm", "device_labor_norm_id": "norm",
    "user_id": "user", "project_id": "project", "report_ids": "site_report",
}
PATTERNS = {"^[A-Z]{2}$": "PL", "^[A-Z]{3}$": "PLN"}
# Treść żądania wymagana, by trasa doszła do sprawdzenia firmy (np. poprawny status, tryb „dodaj do projektu”).
BODY_OVERRIDES = {
    ("POST", "/api/projects/{pid}/status"): {"status": "in_progress"},
    ("POST", "/api/projects/{pid}/cable-calculator"): {"add_to_project": True},
    ("POST", "/api/projects/{pid}/switchboard-calculator"): {"add_to_project": True},
}
# Pole odwołania używane tylko w danym trybie trasy → ustawienia trybu.
FIELD_MODE = {"template_id": {"start": "template"}, "source_project_id": {"start": "project"}}
NOT_REFERENCES = {"tax_id", "client_request_id", "tenant_id", "client_id@/api/auth/login"}  # NIP; wybór firmy (osobny test); OAuth2


def _resolve(s: dict) -> dict:
    while "$ref" in s:
        s = SCHEMAS[s["$ref"].split("/")[-1]]
    return s


def sample(s: dict, name: str = ""):
    """Najprostsza poprawna wartość wg schematu OpenAPI (tak, by żądanie dotarło do kodu trasy)."""
    s = _resolve(s)
    if "anyOf" in s:
        opts = [o for o in s["anyOf"] if _resolve(o).get("type") != "null"]
        return sample(opts[0], name) if opts else None
    if "enum" in s:
        return s["enum"][0]
    if "const" in s:
        return s["const"]
    t = s.get("type")
    if t == "object" or "properties" in s:
        return {k: sample(v, k) for k, v in s.get("properties", {}).items() if k in s.get("required", [])}
    if t == "array":
        return [sample(s.get("items", {}), name) for _ in range(s.get("minItems", 0))]
    if t == "integer":
        return max(1, s.get("minimum", s.get("exclusiveMinimum", 0) + 1))
    if t == "number":
        return max(1, s.get("minimum", 0))
    if t == "boolean":
        return False
    if s.get("format") == "email":
        return "x@example.com"
    if s.get("format") == "uuid":
        return str(uuid.uuid4())
    pat = s.get("pattern", "")
    if pat in PATTERNS:
        return PATTERNS[pat]
    if m := re.fullmatch(r"\^\(([\w|]+)\)\$", pat):  # ^(a|b|c)$ – pierwsza wartość
        return m.group(1).split("|")[0]
    if name == "password":
        return "Haslo-Testowe-123"
    if name == "code":
        return "T-" + uuid.uuid4().hex[:6]  # kody unikalne w firmie
    return "x" * max(1, s.get("minLength", 1))


def body_for(op: dict, method: str = "", path: str = ""):
    rb = op.get("requestBody")
    if not rb:
        return None, None
    ct, spec = next(iter(rb["content"].items()))
    body = sample(spec["schema"])
    if isinstance(body, dict):
        body.update(BODY_OVERRIDES.get((method, path), {}))
    return ct, body


def call(client, method, url, headers, ct=None, body=None):
    if ct == "application/json":
        return client.request(method, url, headers=headers, json=body)
    if ct and "form-data" in ct:
        return client.request(method, url, headers=headers, files={"file": ("x.csv", b"a;b\n", "text/csv")})
    if ct:
        return client.request(method, url, headers=headers, data=body)
    return client.request(method, url, headers=headers)


def tenant_digest(tid) -> str:
    """Suma kontrolna wszystkich danych firmy (tabele firmy + jej członkostwa i konta członków)."""
    from app.db import Base
    from app.models import AuditLog, TenantMember, User
    from app.tenancy import use_tenant

    h = hashlib.sha256()
    with SessionLocal() as db, use_tenant(db, tid):
        for m in sorted(Base.registry.mappers, key=lambda m: m.local_table.name):
            if not hasattr(m.class_, "tenant_id") or m.class_ in (AuditLog, TenantMember):
                continue  # dziennik zdarzeń rośnie z założenia; członkostwa niżej
            pk = m.primary_key
            for r in db.execute(select(m.class_).order_by(*pk)).scalars():
                h.update(repr([getattr(r, c.key) for c in m.column_attrs]).encode())
        members = db.execute(select(TenantMember).where(TenantMember.tenant_id == tid)
                             .order_by(TenantMember.user_id)).scalars().all()
        for tm in members:
            u = db.get(User, tm.user_id)
            h.update(repr((tm.user_id, tm.role, tm.active, u.email, u.password_hash, u.active)).encode())
    return h.hexdigest()


@pytest.fixture(scope="module")
def world(client, auth):
    from app.auth import hash_password
    from app.models import (Assembly, EstimateItem, ItemComponent, LaborNorm, LaborTrade, Material, MaterialCategory,
                            Project, ProjectSection, ProjectTemplate, Supplier, User)
    from app.tenancy import use_tenant
    from app.tenants import create_tenant

    a = TENANT["id"]
    # --- firma A: obiekty z unikatowym znacznikiem ---
    post = lambda url, js: client.post(url, headers=auth, json=js)  # noqa: E731
    assert post("/api/clients", {"name": f"{MARKER} klient"}).status_code == 200
    assert post("/api/suppliers", {"name": f"{MARKER} dostawca"}).status_code == 200
    assert post("/api/templates", {"name": f"{MARKER} szablon", "sections": [{"name": "S1"}]}).status_code == 200
    pa = post("/api/projects", {"name": f"{MARKER} projekt"}).json()["id"]
    with SessionLocal() as db, use_tenant(db, a):
        demo = db.scalars(select(Project).where(Project.id != pa).order_by(Project.id)).first()
    assert client.post(f"/api/projects/{demo.id}/versions", headers=auth, json={}).status_code == 200
    assert client.post(f"/api/projects/{demo.id}/offers", headers=auth, json={}).status_code == 200
    make_user(client, auth, "tylko-firma-a@example.com", "viewer")
    # Werkora: plan Projektowania firmy A (moduł PROJECTS w obu firmach – patrz niżej dla C)
    from app.platform import set_module

    with SessionLocal() as db:
        set_module(db, a, "PROJECTS", True)
        db.commit()
    from tests.test_werkora_plans import make_plan as _plan_bytes

    plan_uid = str(uuid.uuid4())
    r = client.put(f"/api/platform/plans/{plan_uid}", headers={**auth, "Content-Type": "application/x-planer"},
                   params={"name": f"{MARKER} plan", "base_revision": 0}, content=_plan_bytes(MARKER.encode()))
    assert r.status_code == 200, r.text
    r = post("/api/site-reports", {"project_id": demo.id, "note": f"{MARKER} raport",
                                   "labor": [{"worker_name": f"{MARKER} monter", "hours": "8"}]})
    assert r.status_code == 200, r.text
    site_report = r.json()["id"]
    ids = {}
    with SessionLocal() as db, use_tenant(db, a):
        first = lambda cls, *w: db.scalars(select(cls).where(*w).order_by(cls.id)).first().id  # noqa: E731
        ids = {
            "client": first(__import__("app.models", fromlist=["Client"]).Client),
            "supplier": first(Supplier), "template": first(ProjectTemplate), "trade": first(LaborTrade),
            "material": first(Material), "norm": first(LaborNorm), "assembly": first(Assembly),
            "category": first(MaterialCategory), "project": demo.id,
            "section": first(ProjectSection, ProjectSection.project_id == demo.id),
            "item": first(EstimateItem), "component": first(ItemComponent),
            "version": demo.id and db.scalars(select(__import__("app.models", fromlist=["ProjectVersion"])
                                                     .ProjectVersion)).first().id,
            "plan": plan_uid,
            "offer": db.scalars(select(__import__("app.models", fromlist=["Offer"]).Offer)).first().id,
            "user": db.scalar(select(User.id).where(User.email == "tylko-firma-a@example.com")),
            "site_report": site_report,
            # sesja konta z firmy A (tabela globalna – właściciel C nie może jej zobaczyć ani zakończyć)
            "session": db.scalar(select(__import__("app.models", fromlist=["UserSession"]).UserSession.id)
                                 .order_by(__import__("app.models", fromlist=["UserSession"]).UserSession.id)),
        }
    # --- firma C: osobny właściciel, nie należy do A ---
    with SessionLocal() as db:
        owner = User(email="wlasciciel-c@example.com", name="Właściciel C", role="admin",
                     password_hash=hash_password("Haslo-Firmy-C-1"))
        db.add(owner)
        db.flush()
        c = create_tenant(db, "Firma C (izolacja)", owner).id
        set_module(db, c, "PROJECTS", True)
        db.commit()
    r = client.post("/api/auth/login", data={"username": "wlasciciel-c@example.com", "password": "Haslo-Firmy-C-1"})
    assert r.status_code == 200, r.text
    hc = {"Authorization": f"Bearer {r.json()['access_token']}"}
    me = client.get("/api/auth/me", headers=hc).json()
    assert me["tenant_id"] == str(c) and [t["id"] for t in me["tenants"]] == [str(c)], me
    own = {}
    own["client"] = client.post("/api/clients", headers=hc, json={"name": "Klient C"}).json()["id"]
    own["supplier"] = client.post("/api/suppliers", headers=hc, json={"name": "Dostawca C"}).json()["id"]
    own["project"] = client.post("/api/projects", headers=hc, json={"name": "Projekt C"}).json()["id"]
    r = client.post(f"/api/projects/{own['project']}/sections", headers=hc, json={"name": "Sekcja C"})
    own["section"] = next(x["id"] for x in r.json()["sections"] if x["name"] == "Sekcja C")
    r = client.post(f"/api/projects/{own['project']}/items", headers=hc,
                    json={"section_id": own["section"], "source_type": "manual", "name": "Pozycja C",
                          "unit": "szt", "quantity": "1"})
    assert r.status_code == 200, r.text
    own["item"] = next(i["id"] for x in r.json()["sections"] for i in x["items"] if i["name"] == "Pozycja C")
    own["material"] = client.post("/api/materials", headers=hc, json={"code": "C-1", "name": "Materiał C"}).json()["id"]
    own["norm"] = client.post("/api/labor-norms", headers=hc,
                              json={"code": "C-N1", "name": "Norma C", "norm_hours": "1"}).json()["id"]
    assert all(isinstance(v, int) for v in own.values()), own
    return {"a": a, "c": c, "hc": hc, "ids": ids, "own": own, "digest": tenant_digest(a)}


def _path_param_ops():
    out = []
    for method, path, op in OPS:
        params = re.findall(r"{(\w+)}", path)
        if params and path != "/{path:path}":
            out.append(pytest.param(method, path, op, id=f"{method} {path}"))
    return out


@pytest.mark.parametrize("method,path,op", _path_param_ops())
def test_foreign_ids_in_path_give_404(client, world, method, path, op):
    if (method, path) in OWN_KEY_ROUTES:
        pytest.skip(OWN_KEY_ROUTES[(method, path)])
    url = path
    for p in re.findall(r"{(\w+)}", path):
        kind = next((k for (prefix, name), k in PATH_KINDS.items() if path.startswith(prefix) and name == p), None)
        assert kind, f"Nowa trasa {method} {path}: dopisz parametr {{{p}}} do PATH_KINDS albo OWN_KEY_ROUTES"
        url = url.replace("{" + p + "}", str(world["ids"][kind]))
    ct, body = body_for(op, method, path)
    if url.endswith("/compare"):
        url += f"?a={world['ids']['version']}&b={world['ids']['version']}"
    r = call(client, method, url, world["hc"], ct, body)
    assert r.status_code == 404, f"{method} {url}: {r.status_code} {r.text[:300]}"
    assert MARKER not in r.text


def _body_ref_cases():
    out = []
    for method, path, op in OPS:
        rb = op.get("requestBody")
        if not rb or "application/json" not in rb["content"]:
            continue
        props = _resolve(rb["content"]["application/json"]["schema"]).get("properties", {})
        for f in props:
            if f in NOT_REFERENCES or f"{f}@{path}" in NOT_REFERENCES:
                continue
            if f.endswith("_id") or f.endswith("_ids") or f == "ids":
                assert f in BODY_KINDS, f"Nowe pole {f} w {method} {path}: dopisz do BODY_KINDS albo NOT_REFERENCES"
                out.append(pytest.param(method, path, op, f, id=f"{method} {path} [{f}]"))
    return out


@pytest.mark.parametrize("method,path,op,field", _body_ref_cases())
def test_foreign_ids_in_body_are_refused(client, world, method, path, op, field):
    own, foreign = world["own"], world["ids"]
    url = path
    for p in re.findall(r"{(\w+)}", path):
        kind = next(k for (prefix, name), k in PATH_KINDS.items() if path.startswith(prefix) and name == p)
        url = url.replace("{" + p + "}", str(own[kind]))
    _, body = body_for(op, method, path)
    body.update(FIELD_MODE.get(field, {}))
    props = _resolve(op["requestBody"]["content"]["application/json"]["schema"]).get("properties", {})
    for f in props:  # pozostałe odwołania – do obiektów własnej firmy (wymagane i te, które tryb trasy używa)
        if f in BODY_KINDS and f != field and (f in body or path.endswith("-calculator")) and BODY_KINDS[f] in own:
            k = BODY_KINDS[f]
            body[f] = [own[k]] if (f.endswith("_ids") or f == "ids") else own[k]
    k = BODY_KINDS[field]
    body[field] = [foreign[k]] if (field.endswith("_ids") or field == "ids") else foreign[k]
    if path.endswith("/items"):
        body.update(name="Pozycja", unit="szt", quantity="1",
                    source_type="assembly" if field == "source_id" else "manual")
        if field == "source_id":
            body["section_id"] = own["section"]
    if path.endswith("/components"):
        body["kind"] = "labor" if field == "labor_norm_id" else "material"
        body.setdefault("quantity", "1")
    r = client.request(method, url, headers=world["hc"], json=body)
    assert r.status_code in (404, 422), f"{method} {url} {field}={body[field]}: {r.status_code} {r.text[:300]}"
    assert MARKER not in r.text


def _texts(r) -> str:
    """Treść odpowiedzi do przeszukania – także wnętrze plików XLSX (ZIP)."""
    if r.content[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            return "".join(z.read(n).decode("utf-8", "replace") for n in z.namelist() if n.endswith(".xml"))
    return r.content.decode("utf-8", "replace")


def test_lists_and_exports_show_no_data_of_other_tenant(client, world):
    checked = []
    for method, path, _op in OPS:
        if method != "GET" or path in ("/{path:path}",) or ("{" in path and "{fmt}" not in path):
            continue
        urls = [path.replace("{fmt}", f) for f in ("csv", "xlsx")] if "{fmt}" in path else [path]
        for url in urls:
            r = client.get(url, headers=world["hc"])
            if url == "/api/settings/company/logo" and r.status_code == 404:
                continue  # firma C nie ma logo
            assert r.status_code == 200, f"{url}: {r.status_code}"
            body = _texts(r)
            assert MARKER not in body, f"{url} pokazuje dane firmy A"
            assert str(world["a"]) not in body, f"{url} pokazuje id firmy A"
            checked.append(url)
    # trasy z identyfikatorem WŁASNEJ firmy C (szczegóły, eksporty) też bez danych A
    own = world["own"]
    for url in (f"/api/projects/{own['project']}", f"/api/projects/{own['project']}/export/xlsx",
                f"/api/projects/{own['project']}/history", f"/api/materials/{own['material']}"):
        r = client.get(url, headers=world["hc"])
        assert r.status_code == 200 and MARKER not in _texts(r), url
    assert len(checked) >= 25


def test_json_export_contains_only_own_tenant(client, world):
    data = client.get("/api/admin/backup", headers=world["hc"]).json()
    t = data["tables"]
    assert data["tenant_id"] == str(world["c"])
    assert [r["id"] for r in t["tenants"]] == [str(world["c"])]
    assert {r["email"] for r in t["users"]} == {"wlasciciel-c@example.com"}  # bez kont innych firm
    assert all("password_hash" not in r for r in t["users"])
    for name, rows in t.items():
        for r in rows:
            if "tenant_id" in r and name != "audit_log":
                assert r["tenant_id"] == str(world["c"]), name
    text = str(data)
    assert MARKER not in text and ADMIN[0] not in text and "tylko-firma-a@example.com" not in text


def test_audit_log_of_other_tenant_is_invisible(client, world):
    rows = client.get("/api/admin/audit?limit=1000", headers=world["hc"]).json()
    assert rows and {r["user"] for r in rows} <= {"Właściciel C", None}


def test_tenant_switch_to_foreign_tenant_refused(client, world):
    r = client.post("/api/session/tenant", headers=world["hc"], json={"tenant_id": str(world["a"])})
    assert r.status_code in (403, 404)


def test_tenant_a_data_unchanged_after_all_attempts(world, request):
    """Uruchamiany po pozostałych testach modułu (kolejność w pliku)."""
    assert tenant_digest(world["a"]) == world["digest"]


def test_rls_alone_isolates_when_orm_filter_is_switched_off(client, world):
    """Obrona w głąb (tylko CI z RLS): wyłączamy filtr firmy w ORM – sama baza (RLS pod rolą aplikacji)
    nadal nie wydaje danych firmy A."""
    from sqlalchemy import event
    from sqlalchemy.orm import Session

    from app import tenancy
    from tests.conftest import RLS_MODE
    if not RLS_MODE:
        pytest.skip("wymaga PostgreSQL z rolą aplikacji bez BYPASSRLS (zadanie CI backend-rls)")
    event.remove(Session, "do_orm_execute", tenancy._filter_by_tenant)
    try:
        for method, path, _op in OPS:
            if method != "GET" or path == "/{path:path}" or (method, path) in OWN_KEY_ROUTES:
                continue
            url = path
            for p in re.findall(r"{(\w+)}", path):
                kind = next(k for (prefix, name), k in PATH_KINDS.items() if path.startswith(prefix) and name == p)
                url = url.replace("{" + p + "}", str(world["ids"][kind]))
            if url.endswith("/compare"):
                url += f"?a={world['ids']['version']}&b={world['ids']['version']}"
            r = client.get(url, headers=world["hc"])
            if "{" in path:
                assert r.status_code == 404, f"{url}: {r.status_code}"
            assert MARKER not in _texts(r) and str(world["a"]) not in _texts(r), url
    finally:
        event.listen(Session, "do_orm_execute", tenancy._filter_by_tenant)
