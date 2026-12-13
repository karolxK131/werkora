"""Role bazy PostgreSQL dla izolacji firm (etap 3b, E3-04).

Dwie role:

* **właściciel schematu** (np. ``wyceny_owner``) – właściciel tabel, wykonuje migracje
  (``MIGRATION_DATABASE_URL``) i narzędzia operatora. W produkcji: NOSUPERUSER, z BYPASSRLS albo bez
  (FORCE RLS dotyczy też właściciela – bez BYPASSRLS widzi dane tylko w kontekście firmy);
* **rola aplikacji** ``wyceny_app`` – tylko do serwera API (``DATABASE_URL``): NOSUPERUSER, NOBYPASSRLS,
  NOCREATEDB, NOCREATEROLE, wyłącznie SELECT/INSERT/UPDATE/DELETE na tabelach i użycie sekwencji.
  Nie zmienia schematu, nie omija RLS.

Utworzenie / uzgodnienie uprawnień roli aplikacji (uruchamia administrator bazy albo właściciel schematu
z prawem CREATEROLE; hasło NIE w repozytorium – z pliku poza repo lub zmiennej środowiskowej):

    python -m app.db_roles provision --admin-url postgresql+psycopg://wyceny_owner@host/wyceny \\
        --app-role wyceny_app --password-file /etc/wyceny/app-db-password
    python -m app.db_roles check     # sprawdza rolę z DATABASE_URL i stan RLS (kod 0 = OK)

Aplikacja przy starcie wywołuje :func:`verify` – w produkcji odmawia startu, gdy łączy się rolą,
która omija RLS (SUPERUSER/BYPASSRLS), albo gdy którakolwiek tabela firmy nie ma włączonego RLS.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection

RLS_POLICY = "tenant_isolation"
_IDENT = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")


def tenant_tables() -> list[str]:
    """Tabele, które muszą mieć RLS: wszystkie z tenant_id (TenantMixin) oraz audit_log."""
    from .db import Base
    from .models import AuditLog, TenantMixin

    names = {m.class_.__tablename__ for m in Base.registry.mappers if issubclass(m.class_, TenantMixin)}
    names.add(AuditLog.__tablename__)
    return sorted(names)


def role_info(conn: Connection) -> dict:
    r = conn.execute(text("SELECT current_user, rolsuper, rolbypassrls FROM pg_roles "
                          "WHERE rolname = current_user")).one()
    return {"role": r[0], "superuser": bool(r[1]), "bypassrls": bool(r[2])}


def rls_state(conn: Connection) -> dict[str, dict]:
    rows = conn.execute(text(
        "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity, "
        "       EXISTS (SELECT 1 FROM pg_policy p WHERE p.polrelid = c.oid AND p.polname = :pol) "
        "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname = current_schema() AND c.relkind = 'r'"), {"pol": RLS_POLICY}).all()
    return {r[0]: {"enabled": bool(r[1]), "forced": bool(r[2]), "policy": bool(r[3])} for r in rows}


def problems(conn: Connection) -> list[str]:
    """Lista powodów, dla których izolacja firm w bazie NIE jest zapewniona (pusta = OK)."""
    out = []
    info = role_info(conn)
    if info["superuser"]:
        out.append(f"rola {info['role']} jest SUPERUSER (omija RLS)")
    if info["bypassrls"]:
        out.append(f"rola {info['role']} ma BYPASSRLS (omija RLS)")
    state = rls_state(conn)
    for t in tenant_tables():
        s = state.get(t)
        if s is None:
            out.append(f"brak tabeli {t}")
        elif not (s["enabled"] and s["forced"] and s["policy"]):
            out.append(f"tabela {t}: RLS={'tak' if s['enabled'] else 'nie'}, FORCE={'tak' if s['forced'] else 'nie'}, "
                       f"polityka={'tak' if s['policy'] else 'nie'}")
    return out


def verify(engine) -> list[str]:
    """Sprawdzenie przy starcie aplikacji. SQLite – brak RLS z definicji (instalacja lokalna)."""
    if engine.dialect.name != "postgresql":
        return []
    with engine.connect() as conn:
        return problems(conn)


def _ident(name: str) -> str:
    if not _IDENT.match(name):
        raise ValueError(f"Nieprawidłowa nazwa roli: {name!r} (dozwolone: małe litery, cyfry, _)")
    return name


def provision(conn: Connection, app_role: str, password: str | None) -> list[str]:
    """Tworzy (lub uzgadnia) rolę aplikacji i jej uprawnienia. Idempotentne. Zwraca wykonane kroki."""
    role = _ident(app_role)
    owner = conn.execute(text("SELECT tableowner FROM pg_tables WHERE schemaname = current_schema() "
                              "AND tablename = 'alembic_version'")).scalar()
    if owner is None:
        raise RuntimeError("Brak schematu (tabela alembic_version) – najpierw: python -m app.migrate")
    db = conn.execute(text("SELECT current_database()")).scalar()
    schema = conn.execute(text("SELECT current_schema()")).scalar()
    steps = []
    exists = conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": role}).scalar()
    attrs = "LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION"
    if not exists:
        conn.execute(text(f"CREATE ROLE {role} {attrs}"))
        steps.append(f"utworzono rolę {role}")
    else:
        conn.execute(text(f"ALTER ROLE {role} {attrs}"))
        steps.append(f"uzgodniono atrybuty roli {role}")
    if password:
        # Hasło jako literał (CREATE/ALTER ROLE nie przyjmuje parametrów); cudzysłowy podwojone.
        conn.execute(text("ALTER ROLE " + role + " PASSWORD '" + password.replace("'", "''") + "'"))
        steps.append("ustawiono hasło")
    stmts = [
        f'GRANT CONNECT ON DATABASE "{db}" TO {role}',
        f'GRANT USAGE ON SCHEMA "{schema}" TO {role}',
        f'REVOKE CREATE ON SCHEMA "{schema}" FROM {role}',
        f'GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA "{schema}" TO {role}',
        f'GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA "{schema}" TO {role}',
        # Wersja schematu – tylko odczyt (sprawdzenie przy starcie); dziennik migracji danych – brak dostępu.
        f"REVOKE INSERT, UPDATE, DELETE ON alembic_version FROM {role}",
        f'ALTER DEFAULT PRIVILEGES FOR ROLE "{owner}" IN SCHEMA "{schema}" '
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {role}",
        f'ALTER DEFAULT PRIVILEGES FOR ROLE "{owner}" IN SCHEMA "{schema}" GRANT USAGE, SELECT ON SEQUENCES TO {role}',
    ]
    if conn.execute(text("SELECT to_regclass('migration_runs')")).scalar():
        stmts.append(f"REVOKE ALL ON migration_runs FROM {role}")
    for s in stmts:
        conn.execute(text(s))
    steps.append(f"nadano uprawnienia DML w schemacie {schema} (właściciel tabel: {owner})")
    return steps


# Werkora (wspólna baza, faza 3): Czas pracy czyta zlecenia i klientów Wycen. Tylko odczyt, tylko te tabele;
# polityki RLS Wycen (app.tenant_id) obowiązują też rolę Czasu – widzi wyłącznie swoją firmę.
CZAS_ROLE = "czas_app"
SHARED_WITH_CZAS = ("clients", "projects")


def share_with_czas(conn: Connection) -> list[str]:
    """Nadaje roli aplikacji Czasu pracy odczyt wspólnych tabel, jeśli ta rola istnieje (instalacja Werkora)."""
    if not conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": CZAS_ROLE}).scalar():
        return []
    schema = conn.execute(text("SELECT current_schema()")).scalar()
    conn.execute(text(f'GRANT USAGE ON SCHEMA "{schema}" TO {CZAS_ROLE}'))
    for t in SHARED_WITH_CZAS:
        conn.execute(text(f'GRANT SELECT ON "{schema}".{t} TO {CZAS_ROLE}'))
    return [f"Czas pracy ({CZAS_ROLE}) może czytać: {', '.join(SHARED_WITH_CZAS)} (pod RLS firmy)"]


def _read_password(a) -> str | None:
    if a.password_file:
        return Path(a.password_file).read_text(encoding="utf-8").strip()
    return os.environ.get("WYCENY_APP_DB_PASSWORD") or None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.db_roles", description="Role PostgreSQL i stan RLS")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("provision", help="utwórz/uzgodnij rolę aplikacji")
    p.add_argument("--admin-url", help="adres roli z prawem CREATEROLE (domyślnie MIGRATION_DATABASE_URL)")
    p.add_argument("--app-role", default="wyceny_app")
    p.add_argument("--password-file", help="plik z hasłem roli (poza repozytorium); "
                                           "albo zmienna WYCENY_APP_DB_PASSWORD")
    c = sub.add_parser("check", help="sprawdź rolę z DATABASE_URL i RLS")
    c.add_argument("--url", help="domyślnie DATABASE_URL")
    a = ap.parse_args(argv)

    from .config import settings

    if a.cmd == "provision":
        url = a.admin_url or settings.migration_database_url
        if url.startswith("sqlite"):
            print("SQLite nie ma ról ani RLS – nic do zrobienia.")
            return 0
        eng = create_engine(url)
        with eng.begin() as conn:
            for s in provision(conn, a.app_role, _read_password(a)) + share_with_czas(conn):
                print("•", s)
        eng.dispose()
        return 0
    eng = create_engine(a.url or settings.database_url)
    found = verify(eng)
    eng.dispose()
    if found:
        print("Izolacja firm w bazie NIE jest zapewniona:", *found, sep="\n  - ")
        return 2
    print("OK: rola bez SUPERUSER/BYPASSRLS, RLS + FORCE + polityka na wszystkich tabelach firm"
          if not (a.url or settings.database_url).startswith("sqlite") else "SQLite – RLS nie dotyczy.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
