"""Werkora – wspólna baza, faza 2: wiele firm Werkory w jednej instalacji Czasu pracy i izolacja w bazie (RLS)."""

import dataclasses
import uuid

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url

from app.core.config import settings
from app.core.db import SessionLocal, engine
from app.identity import platform
from app.org.models import Company
from tests.test_employees import new_employee

FIRM_A = "aaaaaaaa-0000-4000-8000-00000000000a"
FIRM_B = "bbbbbbbb-0000-4000-8000-00000000000b"


def me_body(uid, email, tenant, name, firm_role="owner", time_role="owner"):
    return {"user": {"id": uid, "name": name, "email": email},
            "tenant": {"id": tenant, "name": name, "role": firm_role},
            "modules": [{"code": "TIME", "name": "Czas pracy", "path": "/czas/", "color": "#000", "role": time_role}]}


@pytest.fixture
def firms(monkeypatch):
    """Platforma z dwiema firmami; każda sesja (wartość cookie) należy do innej osoby. Bez PLATFORM_TENANT_ID."""
    on = dataclasses.replace(platform.settings, platform_url="http://platforma.test", platform_tenant_id="")
    monkeypatch.setattr(platform, "settings", on)
    replies = {
        "szef-a": (200, me_body(11, "szef@a.pl", FIRM_A, "Firma A")),
        "szef-b": (200, me_body(22, "szef@b.pl", FIRM_B, "Firma B")),
        "monter-a": (200, me_body(33, "monter@a.pl", FIRM_A, "Firma A", "member", "employee")),
    }
    monkeypatch.setattr(platform, "fetch_me", lambda _n, v: replies[v])
    platform._cache.clear()
    yield replies
    platform._cache.clear()


def as_(client, session):
    client.cookies.clear()
    client.cookies.set("wyceny_session", session)
    client.cookies.set("wyceny_csrf", "csrf")
    return client


def headers():
    return {"X-CSRF-Token": "csrf"}


def test_each_werkora_firm_gets_own_company(client, firms):
    a = as_(client, "szef-a").get("/api/v1/me")
    assert a.status_code == 200, a.text
    assert a.json()["company_name"] == "Firma A"
    b = as_(client, "szef-b").get("/api/v1/me")
    assert b.status_code == 200 and b.json()["company_name"] == "Firma B"
    with SessionLocal() as db:
        tenants = {str(c.tenant_id): c.name for c in db.scalars(select(Company).where(Company.tenant_id.isnot(None)))}
    assert tenants == {FIRM_A: "Firma A", FIRM_B: "Firma B"}
    # ponowne wejście nie zakłada drugiej firmy
    assert as_(client, "szef-a").get("/api/v1/me").json()["company_name"] == "Firma A"


def test_firms_do_not_see_each_other(client, firms):
    as_(client, "szef-a")
    new_employee(client, headers(), "Adam", "Z-Firmy-A")
    as_(client, "szef-b")
    new_employee(client, headers(), "Bogdan", "Z-Firmy-B")
    names_b = {e["last_name"] for e in client.get("/api/v1/employees").json()}
    assert names_b == {"Z-Firmy-B"}
    users_b = {u["email"] for u in client.get("/api/v1/users").json()}
    assert users_b == {"szef@b.pl"}
    names_a = {e["last_name"] for e in as_(client, "szef-a").get("/api/v1/employees").json()}
    assert names_a == {"Z-Firmy-A"}


def test_employee_joins_existing_firm(client, firms):
    assert as_(client, "szef-a").get("/api/v1/me").status_code == 200
    r = as_(client, "monter-a").get("/api/v1/me")
    assert r.status_code == 200 and r.json()["role"] == "EMPLOYEE" and r.json()["company_name"] == "Firma A"


# ---------- RLS: druga warstwa w bazie (rola aplikacji, która nie jest właścicielem tabel) ----------

APP_ROLE = "czas_rls_test"


@pytest.fixture
def app_role_engine():
    with engine.connect() as c:
        if not c.execute(text("SELECT rolsuper OR rolcreaterole FROM pg_roles WHERE rolname = current_user")).scalar():
            pytest.skip("test RLS wymaga roli, która może tworzyć role (CI, lokalny PostgreSQL)")
    schema = settings.db_schema or "public"
    with engine.begin() as c:
        c.execute(text(f"DROP OWNED BY {APP_ROLE}") if c.execute(
            text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": APP_ROLE}).scalar() else text("SELECT 1"))
        c.execute(text(f"DROP ROLE IF EXISTS {APP_ROLE}"))
        c.execute(text(f"CREATE ROLE {APP_ROLE} LOGIN PASSWORD 'rls-test' NOSUPERUSER NOBYPASSRLS"))
        c.execute(text(f'GRANT USAGE ON SCHEMA "{schema}" TO {APP_ROLE}'))
        c.execute(text(f'GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA "{schema}" TO {APP_ROLE}'))
        c.execute(text(f'GRANT USAGE ON ALL SEQUENCES IN SCHEMA "{schema}" TO {APP_ROLE}'))
    url = make_url(settings.database_url).set(username=APP_ROLE, password="rls-test")
    args = {"options": f"-csearch_path={settings.db_schema},public"} if settings.db_schema else {}
    eng = create_engine(url, connect_args=args)
    yield eng
    eng.dispose()
    with engine.begin() as c:
        c.execute(text(f"DROP OWNED BY {APP_ROLE}"))
        c.execute(text(f"DROP ROLE {APP_ROLE}"))


def _rls_on_owner_tables():
    """Testy tworzą schemat z modeli (bez migracji) – polityki z migracji 0012 zakładamy tak samo jak ona."""
    import importlib.util
    import pathlib

    p = pathlib.Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0012_werkora_firmy_rls.py"
    spec = importlib.util.spec_from_file_location("m0012", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)

    class Op:
        def __init__(self, conn):
            self.conn = conn

        def execute(self, sql):
            self.conn.execute(text(sql))

    with engine.begin() as c:
        op = Op(c)
        op.execute(m.FUNCTIONS)
        for t in m.COMPANY_TABLES:
            op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
            op.execute(f"CREATE POLICY company_isolation ON {t} USING (company_id = werkora_company_id())")
        for t in m.NULLABLE_COMPANY_TABLES:
            op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
            op.execute(f"CREATE POLICY company_isolation ON {t} USING (company_id IS NULL OR company_id = "
                       "werkora_company_id())")
        op.execute("ALTER TABLE companies ENABLE ROW LEVEL SECURITY")
        op.execute("CREATE POLICY company_isolation ON companies USING (id = werkora_company_id() OR "
                   "(tenant_id IS NOT NULL AND tenant_id = werkora_tenant_id()))")


def test_rls_isolates_firms_for_app_role(client, firms, app_role_engine):
    as_(client, "szef-a")
    new_employee(client, headers(), "Adam", "A")
    as_(client, "szef-b")
    new_employee(client, headers(), "Bogdan", "B")
    _rls_on_owner_tables()
    with SessionLocal() as db:
        ids = {str(c.tenant_id): c.id for c in db.scalars(select(Company).where(Company.tenant_id.isnot(None)))}
    with app_role_engine.connect() as c:
        def visible(company_id, tenant=""):
            c.execute(text("SELECT set_config('app.company_id', :c, false), set_config('app.tenant_id', :t, false)"),
                      {"c": company_id, "t": tenant})
            return (c.execute(text("SELECT last_name FROM employees ORDER BY 1")).scalars().all(),
                    c.execute(text("SELECT count(*) FROM users")).scalar(),
                    c.execute(text("SELECT name FROM companies ORDER BY 1")).scalars().all())

        assert visible(str(ids[FIRM_A])) == (["A"], 1, ["Firma A"])
        assert visible(str(ids[FIRM_B])) == (["B"], 1, ["Firma B"])
        assert visible("") == ([], 0, [])  # bez kontekstu firmy – żadnych danych firm
        assert visible("", FIRM_B)[2] == ["Firma B"]  # po firmie Werkory widać tylko jej firmę
        # zapis do cudzej firmy odrzucony przez bazę
        c.execute(text("SELECT set_config('app.company_id', :c, false)"), {"c": str(ids[FIRM_A])})
        with pytest.raises(Exception, match="row-level security"):
            c.execute(text("INSERT INTO positions (company_id, name) VALUES (:b, 'X')"), {"b": ids[FIRM_B]})
        c.rollback()


def test_app_works_for_app_role_through_platform(client, firms, app_role_engine, monkeypatch):
    """Całe żądanie przez rolę aplikacji z RLS: kontekst firmy ustawiany przy uwierzytelnieniu."""
    assert as_(client, "szef-a").get("/api/v1/me").status_code == 200  # firma założona (rola właściciela)
    _rls_on_owner_tables()
    from sqlalchemy.orm import sessionmaker

    from app.core import db as db_mod
    from app.main import app as fastapi_app

    AppSession = sessionmaker(bind=app_role_engine, autoflush=False, expire_on_commit=False)

    def get_db():
        s = AppSession()
        try:
            yield s
        finally:
            s.close()

    fastapi_app.dependency_overrides[db_mod.get_db] = get_db
    try:
        platform._cache.clear()
        r = as_(client, "monter-a").get("/api/v1/me")
        assert r.status_code == 200, r.text
        assert r.json()["company_name"] == "Firma A" and r.json()["role"] == "EMPLOYEE"
        r = as_(client, "szef-a").post("/api/v1/org/positions", headers=headers(), json={"name": "Elektryk"})
        assert r.status_code in (200, 201), r.text
        assert [p["name"] for p in client.get("/api/v1/org/positions").json()] == ["Elektryk"]
    finally:
        fastapi_app.dependency_overrides.pop(db_mod.get_db, None)
    assert str(uuid.UUID(FIRM_A)) == FIRM_A
