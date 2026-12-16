"""Row-Level Security i role bazy (etap 3b, E3-04). Tylko PostgreSQL; na SQLite pomijane.

Każdy test działa na osobnej bazie (scratch_db) po pełnych migracjach i z rolą aplikacji utworzoną przez
app.db_roles – tak jak w produkcji. Zapytania są celowo surowym SQL, z pominięciem filtra firmy w ORM:
sprawdzamy, że sama baza nie wyda ani nie przyjmie danych innej firmy.
"""

import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError, ProgrammingError

from app.config import settings

pytestmark = pytest.mark.skipif(settings.is_sqlite, reason="test wymaga PostgreSQL")

SET = text("SELECT set_config('app.tenant_id', :t, true)")


@pytest.fixture()
def rls_db(scratch_db):
    """(adres właściciela, adres roli aplikacji, id firmy A, id firmy B) na zmigrowanej bazie z danymi."""
    from app import db_roles, migrate

    migrate.upgrade(scratch_db)
    role = f"wyceny_app_t{uuid.uuid4().hex[:8]}"
    pw = uuid.uuid4().hex
    owner = create_engine(scratch_db)
    a, b = uuid.uuid4(), uuid.uuid4()
    with owner.begin() as c:
        db_roles.provision(c, role, pw)
        for tid, name in ((a, "Firma A"), (b, "Firma B")):
            c.execute(text("INSERT INTO tenants (id, name, status, created_at, updated_at) "
                           "VALUES (:id, :n, 'active', now(), now())"), {"id": tid, "n": name})
    app_url = make_url(scratch_db).set(username=role, password=pw).render_as_string(hide_password=False)
    app_eng = create_engine(app_url)
    with app_eng.begin() as c:  # dane wstawione rolą aplikacji, każda firma w swoim kontekście
        for tid, names in ((a, ["A1", "A2"]), (b, ["B1"])):
            c.execute(SET, {"t": str(tid)})
            for n in names:
                c.execute(text("INSERT INTO clients (tenant_id, name, contact_person, email, phone, address, tax_id, "
                               "notes, created_at, updated_at) VALUES (:t, :n, '', '', '', '', '', '', now(), now())"),
                          {"t": tid, "n": n})
    yield scratch_db, app_url, a, b
    app_eng.dispose()
    with owner.begin() as c:
        c.execute(text(f"REASSIGN OWNED BY {role} TO CURRENT_USER"))
        c.execute(text(f"DROP OWNED BY {role}"))
    owner.dispose()
    admin = create_engine(make_url(scratch_db).set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f"DROP DATABASE IF EXISTS \"{make_url(scratch_db).database}\" WITH (FORCE)"))
        c.execute(text(f"DROP ROLE IF EXISTS {role}"))
    admin.dispose()


def names(c, tid=None):
    if tid is not None:
        c.execute(SET, {"t": str(tid)})
    return sorted(c.execute(text("SELECT name FROM clients")).scalars())


def test_every_tenant_table_has_forced_rls_and_policy(rls_db):
    from app import db_roles
    owner_url, app_url, *_ = rls_db
    eng = create_engine(app_url)
    with eng.connect() as c:
        state = db_roles.rls_state(c)
        assert db_roles.problems(c) == []  # rola aplikacji: bez SUPERUSER/BYPASSRLS, RLS wszędzie
        info = db_roles.role_info(c)
    eng.dispose()
    assert not info["superuser"] and not info["bypassrls"]
    tables = db_roles.tenant_tables()
    assert len(tables) == 31  # 30 tabel z tenant_id (z documents 5a, assembly_versions i settings_changes 5b, Werkora: tenant_modules, member_module_roles, plan_files, raporty z budowy: site_reports, site_report_materials, site_report_labor) + audit_log
    for t in tables:
        assert state[t] == {"enabled": True, "forced": True, "policy": True}, t
    for t in ("users", "tenants", "tenant_members", "markets"):  # globalne – świadomie bez RLS
        assert not state[t]["enabled"], t


def test_no_context_sees_nothing_and_each_tenant_sees_only_own_rows(rls_db):
    _, app_url, a, b = rls_db
    eng = create_engine(app_url)
    with eng.connect() as c:
        assert names(c) == []  # brak firmy = brak danych (nie: wszystkie)
        assert names(c, a) == ["A1", "A2"]
        assert names(c, b) == ["B1"]
        c.execute(SET, {"t": str(uuid.uuid4())})  # firma nieistniejąca
        assert names(c) == []
        c.rollback()
    eng.dispose()


def test_writes_cannot_cross_tenants(rls_db):
    _, app_url, a, b = rls_db
    eng = create_engine(app_url)
    with eng.connect() as c:
        c.execute(SET, {"t": str(a)})
        assert c.execute(text("UPDATE clients SET notes = 'x'")).rowcount == 2  # tylko wiersze A
        assert c.execute(text("DELETE FROM clients WHERE name = 'B1'")).rowcount == 0
        c.commit()
    for stmt in ("INSERT INTO clients (tenant_id, name, contact_person, email, phone, address, tax_id, notes, "
                 "created_at, updated_at) VALUES (:b, 'obcy', '', '', '', '', '', '', now(), now())",
                 "UPDATE clients SET tenant_id = :b WHERE name = 'A1'"):
        with eng.connect() as c:
            c.execute(SET, {"t": str(a)})
            with pytest.raises(DBAPIError, match="row-level security"):
                c.execute(text(stmt), {"b": b})
            c.rollback()
    with eng.connect() as c:
        assert names(c, b) == ["B1"]
        assert c.execute(text("SELECT notes FROM clients")).scalar() == ""  # B nietknięta
        assert names(c, a) == ["A1", "A2"]
        c.rollback()
    eng.dispose()


def test_tenant_setting_is_transaction_local(rls_db):
    """Ustawienie firmy znika z końcem transakcji – połączenie z puli nie „pamięta” poprzedniej firmy."""
    _, app_url, a, _b = rls_db
    eng = create_engine(app_url, pool_size=1, max_overflow=0)
    with eng.connect() as c:
        assert names(c, a) == ["A1", "A2"]
        c.commit()
        assert names(c) == []
        c.rollback()
    with eng.connect() as c:  # to samo połączenie fizyczne z puli
        assert names(c) == []
        c.rollback()
    eng.dispose()


def test_app_role_cannot_change_schema_or_switch_off_rls(rls_db):
    _, app_url, a, _b = rls_db
    eng = create_engine(app_url)
    for stmt in ("CREATE TABLE obca (id int)", "ALTER TABLE clients DISABLE ROW LEVEL SECURITY",
                 "ALTER TABLE clients NO FORCE ROW LEVEL SECURITY", "DROP POLICY tenant_isolation ON clients",
                 "DELETE FROM alembic_version", "SET ROLE postgres"):
        with eng.connect() as c:
            with pytest.raises((ProgrammingError, DBAPIError)):
                c.execute(text(stmt))
            c.rollback()
    with eng.connect() as c:  # row_security=off dla roli bez BYPASSRLS = błąd zamiast ominięcia polityk
        c.execute(text("SET row_security = off"))
        with pytest.raises(DBAPIError, match="row-level security"):
            c.execute(text("SELECT count(*) FROM clients"))
        c.rollback()
    eng.dispose()


def test_audit_log_account_events_and_tenant_events_are_separated(rls_db):
    _, app_url, a, b = rls_db
    eng = create_engine(app_url)
    ins = text("INSERT INTO audit_log (tenant_id, ts, action, entity, detail) VALUES (:t, now(), :a, 'user', '{}') "
               "RETURNING id")
    with eng.begin() as c:
        c.execute(ins, {"t": None, "a": "login"})  # zdarzenie konta bez firmy
        c.execute(SET, {"t": str(a)})
        c.execute(ins, {"t": a, "a": "create"})
    with eng.connect() as c:
        c.execute(SET, {"t": str(a)})
        assert c.execute(text("SELECT action FROM audit_log")).scalars().all() == ["create"]
        with pytest.raises(DBAPIError, match="row-level security"):
            c.execute(ins, {"t": None, "a": "podszyte"})  # w kontekście firmy nie zapisze wpisu „bez firmy”
        c.rollback()
        c.execute(SET, {"t": str(b)})
        assert c.execute(text("SELECT count(*) FROM audit_log")).scalar() == 0
        c.rollback()
        assert c.execute(text("SELECT action FROM audit_log")).scalars().all() == ["login"]
        c.rollback()
    eng.dispose()


def test_orm_session_carries_tenant_to_database(rls_db):
    """app.tenancy przenosi firmę do bazy: na początku transakcji, przy zmianie firmy i po commit."""
    from sqlalchemy.orm import Session

    from app.tenancy import all_tenants, set_tenant, use_tenant
    _, app_url, a, b = rls_db
    eng = create_engine(app_url, pool_size=1, max_overflow=0)
    raw = text("SELECT name FROM clients ORDER BY name")  # surowy SQL – bez filtra ORM
    with Session(eng) as s:
        set_tenant(s, a)  # przed transakcją
        assert s.execute(raw).scalars().all() == ["A1", "A2"]
        set_tenant(s, b)  # w trakcie transakcji
        assert s.execute(raw).scalars().all() == ["B1"]
        with use_tenant(s, a):
            assert s.execute(raw).scalars().all() == ["A1", "A2"]
        assert s.execute(raw).scalars().all() == ["B1"]
        s.commit()
        assert s.execute(raw).scalars().all() == ["B1"]  # nowa transakcja – firma ustawiona ponownie
        with all_tenants(s):  # tryb operatora pod rolą aplikacji nie omija RLS
            assert s.execute(raw).scalars().all() == []
        set_tenant(s, None)
        assert s.execute(raw).scalars().all() == []
    eng.dispose()


def test_startup_check_refuses_roles_that_bypass_rls(rls_db, monkeypatch):
    import dataclasses

    from app import db_roles, main
    owner_url, app_url, *_ = rls_db
    owner = create_engine(owner_url)
    with owner.connect() as c:
        info = db_roles.role_info(c)
    if info["superuser"] or info["bypassrls"]:  # w CI właściciel to superużytkownik
        assert db_roles.verify(owner)
        monkeypatch.setattr(main, "engine", owner)
        monkeypatch.setattr(main, "cfg", dataclasses.replace(main.cfg, rls_check="strict"))
        with pytest.raises(RuntimeError, match="Izolacja firm"):
            main.check_rls()
        monkeypatch.setattr(main, "engine", create_engine(app_url))
        main.check_rls()  # rola aplikacji – start dozwolony
        main.engine.dispose()
    with owner.begin() as c:  # tabela bez RLS też blokuje start
        c.execute(text("ALTER TABLE offers NO FORCE ROW LEVEL SECURITY"))
    app_eng = create_engine(app_url)
    assert any("offers" in p for p in db_roles.verify(app_eng))
    app_eng.dispose()
    owner.dispose()


def test_production_always_checks_rls(monkeypatch):
    from app import config
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "x" * 40 + "-prod-test-key")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://wyceny_app@db/wyceny")
    monkeypatch.setenv("RLS_CHECK", "off")
    assert config.load_settings().rls_check == "strict"


def test_rls_migration_downgrade_and_upgrade(rls_db):
    from alembic import command

    from app import db_roles, migrate
    owner_url, app_url, a, _b = rls_db
    cfg = migrate.alembic_config(owner_url)
    command.downgrade(cfg, "e3a1f0c2b7d9")
    eng = create_engine(app_url)
    with eng.connect() as c:
        assert not any(s["enabled"] for t, s in db_roles.rls_state(c).items() if t in db_roles.tenant_tables())
        assert names(c) == ["A1", "A2", "B1"]  # bez RLS – dane zostały, nic nie usunięto
        c.rollback()
    command.upgrade(cfg, "head")
    with eng.connect() as c:
        assert db_roles.problems(c) == []
        assert names(c) == []
        assert names(c, a) == ["A1", "A2"]
        c.rollback()
    eng.dispose()
