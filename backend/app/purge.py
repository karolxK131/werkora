"""Kontrolowane usuwanie danych niezmiennych: usunięcie firmy (E7-04c, J-4) i retencja (E7-04e, J-3/J-5).

Zwykła aplikacja NIE może usunąć wystawionych ofert, dokumentów, zatwierdzonych wersji ani historii (etap 5b:
strażnik ORM + wyzwalacze w bazie). Ten moduł to jedyna, świadoma furtka – tylko dla operatora:

* PostgreSQL: połączenie rolą WŁAŚCICIELA schematu (MIGRATION_DATABASE_URL), w transakcji
  ``SET LOCAL wyceny.purge = 'on'``. Funkcja wyzwalacza przepuszcza zmianę wyłącznie wtedy, gdy oba warunki
  są spełnione (rola aplikacji wyceny_app nie jest właścicielem tabel, więc ustawienie zmiennej nic jej nie da).
  RLS z FORCE obowiązuje także właściciela – usuwamy zawsze w kontekście jednej firmy (``app.tenant_id``).
* SQLite (instalacja lokalna): wyzwalacze ochronne są zdejmowane i przywracane w TEJ SAMEJ transakcji
  (DDL w SQLite jest transakcyjny – przy błędzie wracają same).
"""
from __future__ import annotations

import logging
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone

from sqlalchemy import create_engine, delete, select, text, update
from sqlalchemy.engine import Connection

from .config import settings

log = logging.getLogger("wyceny.purge")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def owner_engine():
    return create_engine(settings.migration_database_url, future=True)


@contextmanager
def purge_connection(engine=None):
    from .immutability import SQLITE_DROP, SQLITE_GUARDS

    eng = engine or owner_engine()
    try:
        with eng.begin() as conn:
            if conn.dialect.name == "postgresql":
                conn.execute(text("SET LOCAL wyceny.purge = 'on'"))
            else:
                for sql in SQLITE_DROP:
                    conn.exec_driver_sql(sql)
            yield conn
            if conn.dialect.name != "postgresql":
                for sql in SQLITE_GUARDS:
                    conn.exec_driver_sql(sql)
    finally:
        if engine is None:
            eng.dispose()


def set_conn_tenant(conn: Connection, tenant_id) -> None:
    if conn.dialect.name == "postgresql":
        conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant_id) if tenant_id else ""})


def delete_files(keys) -> list[str]:
    """Usuwa pliki z magazynu dokumentów; zwraca klucze, których nie udało się usunąć."""
    from .storage import get_storage

    st, failed = get_storage(), []
    for k in keys:
        try:
            st.delete(k)
        except Exception as e:  # noqa: BLE001
            log.error("Nie usunięto pliku %s: %s", k, type(e).__name__)
            failed.append(k)
    return failed


def anonymize_user_row(conn: Connection, user_id: int) -> None:
    """Konto osoby po usunięciu: bez e-maila, imienia, hasła i MFA; wiersz zostaje dla spójności historii."""
    import secrets

    from .auth import hash_password
    from .models import User, UserRecoveryCode, UserSession

    users, sessions, codes = User.__table__, UserSession.__table__, UserRecoveryCode.__table__
    conn.execute(update(users).where(users.c.id == user_id).values(
        email=f"usuniety-{user_id}@usuniety.invalid", name=f"Usunięty użytkownik #{user_id}",
        password_hash=hash_password(secrets.token_urlsafe(24)), active=False, must_change_password=False,
        totp_secret=None, totp_pending_secret=None, totp_enabled_at=None, totp_last_step=None,
        token_version=users.c.token_version + 1, deleted_at=_now()))
    conn.execute(delete(sessions).where(sessions.c.user_id == user_id))
    conn.execute(delete(codes).where(codes.c.user_id == user_id))


def purge_tenant(tenant_id, engine=None) -> dict:
    """Usuwa wszystkie dane firmy z bazy i magazynu. Konta należące tylko do tej firmy są anonimizowane;
    konta z członkostwem w innych firmach zostają nietknięte."""
    from .db import Base
    from .models import Document, Tenant, TenantMember, UserSession

    tid = uuid.UUID(str(tenant_id))
    tenants, members, docs = Tenant.__table__, TenantMember.__table__, Document.__table__
    counts: dict[str, int] = {}
    with purge_connection(engine) as conn:
        name = conn.execute(select(tenants.c.name).where(tenants.c.id == tid)).scalar()
        if name is None:
            raise LookupError(f"Nie ma firmy {tid}")
        set_conn_tenant(conn, tid)
        keys = list(conn.execute(select(docs.c.storage_key).where(docs.c.tenant_id == tid)).scalars())
        member_ids = list(conn.execute(select(members.c.user_id).where(members.c.tenant_id == tid)).scalars())
        for table in reversed(Base.metadata.sorted_tables):
            if table.name == "tenants" or "tenant_id" not in table.c:
                continue
            n = conn.execute(delete(table).where(table.c.tenant_id == tid)).rowcount or 0
            if n:
                counts[table.name] = n
        set_conn_tenant(conn, None)
        orphans = [u for u in member_ids
                   if conn.execute(select(members.c.id).where(members.c.user_id == u).limit(1)).first() is None]
        for u in orphans:
            anonymize_user_row(conn, u)
        conn.execute(delete(UserSession.__table__).where(UserSession.__table__.c.tenant_id == tid))
        conn.execute(delete(tenants).where(tenants.c.id == tid))
    from .storage import get_storage

    try:
        keys = sorted(set(keys) | set(get_storage().keys(f"{tid}/")))
    except Exception as e:  # noqa: BLE001
        log.error("Lista plików firmy niedostępna: %s", type(e).__name__)
    failed = delete_files(keys)
    log.info("Usunięto firmę %s (%s): %s; plików: %d; konta zanonimizowane: %d", tid, name, counts,
             len(keys) - len(failed), len(orphans))
    return {"tenant_id": str(tid), "name": name, "rows": counts, "files_deleted": len(keys) - len(failed),
            "files_failed": failed, "accounts_anonymized": len(orphans)}


GRACE_DAYS = 30  # J-4


def due_for_deletion(engine=None) -> list[tuple[str, str, datetime]]:
    from datetime import timedelta

    from .models import Tenant

    t = Tenant.__table__
    eng = engine or owner_engine()
    try:
        with eng.connect() as conn:
            rows = conn.execute(select(t.c.id, t.c.name, t.c.deletion_requested_at).where(
                t.c.status == "deletion_pending",
                t.c.deletion_requested_at <= _now() - timedelta(days=GRACE_DAYS))).all()
    finally:
        if engine is None:
            eng.dispose()
    return [(str(r[0]), r[1], r[2]) for r in rows]
