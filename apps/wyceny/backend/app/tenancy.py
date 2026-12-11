"""Kontekst firmy (etap 3, E3-03): jedno miejsce, które pilnuje izolacji danych w aplikacji.

* Każda sesja bazy ma w ``session.info`` aktywną firmę (``tenant_id``) – ustawianą przy uwierzytelnieniu
  żądania (app.auth.current_user) albo jawnie w skryptach (``use_tenant``).
* Każde zapytanie ORM o dane firmy (klasy z ``TenantMixin``) dostaje automatycznie warunek
  ``tenant_id = <aktywna firma>`` – także zapytania z ``db.get``, relacje i zapytania zliczające.
* Zapytanie o dane firmy bez ustawionej firmy kończy się błędem (zamiast zwrócić dane wszystkich firm).
  Jedyny wyjątek to świadome ``all_tenants(session)`` w narzędziach operatora i migracjach danych.
* Nowe obiekty dostają tenant_id aktywnej firmy; próba zapisu obiektu innej firmy = błąd.

Druga, niezależna warstwa w PostgreSQL to Row-Level Security (etap 3b, migracja f3b4c5d6e7a8):
aktywna firma trafia też do ustawienia transakcji ``app.tenant_id`` (``set_config(..., true)``) – na
początku każdej transakcji i przy każdej zmianie firmy w trakcie. Polityki RLS wpuszczają tylko wiersze
tej firmy, więc nawet zapytanie z pominięciem filtra ORM (np. surowy SQL) nie zobaczy cudzych danych,
o ile aplikacja łączy się rolą bez BYPASSRLS (app/db_roles.py). Tryb ``all_tenants`` ustawia pusty
kontekst: pod rolą aplikacji nie widzi żadnych danych firm – jest przeznaczony dla roli właściciela.
"""

from __future__ import annotations

import uuid
from contextlib import contextmanager

from sqlalchemy import event, text
from sqlalchemy.orm import ORMExecuteState, Session, with_loader_criteria
from sqlalchemy.sql.util import find_tables

from .models import AuditLog, TenantMixin

ALL = "__all_tenants__"


class TenantContextError(RuntimeError):
    pass


_SET_GUC = text("SELECT set_config('app.tenant_id', :t, true)")


def _guc_value(session: Session) -> str:
    t = session.info.get("tenant_id")
    return "" if t in (None, ALL) else str(t)


def _sync_guc(session: Session, connection=None) -> None:
    """Przenosi aktywną firmę do ustawienia transakcji PostgreSQL (dla RLS). SQLite – nic."""
    if connection is None:
        if not session.in_transaction():
            return  # ustawi after_begin przy starcie transakcji
        connection = session.connection()
    if connection.dialect.name == "postgresql":
        connection.execute(_SET_GUC, {"t": _guc_value(session)})


def _set(session: Session, value) -> None:
    session.info["tenant_id"] = value
    _sync_guc(session)


def _flush_pending(session: Session) -> None:
    """Zmiany z bloku zapisujemy w kontekście tej firmy, zanim kontekst wróci do poprzedniego
    (inaczej zapis przy późniejszym commit trafiłby na RLS innej firmy albo „bez firmy”)."""
    if session.new or session.dirty or session.deleted:
        session.flush()


def _restore(session: Session, value) -> None:
    """Przywrócenie firmy po bloku ``use_tenant``/``all_tenants``. Gdy transakcja jest już przerwana
    błędem, nie zasłaniamy go drugim: ustawienie transakcji i tak zniknie przy jej wycofaniu."""
    session.info["tenant_id"] = value
    tx = session.get_transaction()
    if tx is None or not tx.is_active:
        return
    try:
        _sync_guc(session)
    except Exception:  # noqa: BLE001
        pass


def set_tenant(session: Session, tenant_id: uuid.UUID | str | None) -> None:
    _set(session, uuid.UUID(str(tenant_id)) if tenant_id else None)


def current_tenant(session: Session) -> uuid.UUID | None:
    t = session.info.get("tenant_id")
    return None if t in (None, ALL) else t


@contextmanager
def use_tenant(session: Session, tenant_id):
    prev = session.info.get("tenant_id")
    set_tenant(session, tenant_id)
    try:
        yield
        _flush_pending(session)
    finally:
        _restore(session, prev)


@contextmanager
def all_tenants(session: Session):
    """Bez filtra firmy – tylko narzędzia operatora, migracje danych i testy."""
    prev = session.info.get("tenant_id")
    _set(session, ALL)
    try:
        yield
        _flush_pending(session)
    finally:
        _restore(session, prev)


@event.listens_for(Session, "after_begin")
def _guc_on_begin(session: Session, _transaction, connection) -> None:
    _sync_guc(session, connection)


def _is_tenant_class(cls) -> bool:
    return issubclass(cls, TenantMixin) or cls is AuditLog


def _touches_tenant_data(state: ORMExecuteState) -> bool:
    return any(_is_tenant_class(m.class_) for m in state.all_mappers)


_TENANT_TABLE_NAMES: frozenset[str] | None = None


def _tenant_table_names() -> frozenset[str]:
    global _TENANT_TABLE_NAMES
    if _TENANT_TABLE_NAMES is None:
        from .db import Base
        _TENANT_TABLE_NAMES = frozenset(m.local_table.name for m in Base.registry.mappers if _is_tenant_class(m.class_))
    return _TENANT_TABLE_NAMES


def _core_tenant_tables(state: ORMExecuteState) -> list[str]:
    """Tabele firm w zapytaniu Core (np. ``table.select()``) – takie zapytanie NIE dostaje filtra firmy
    z with_loader_criteria, więc w kontekście firmy jest zabronione (przegląd 3b: eksport JSON)."""
    if state.is_orm_statement or state.all_mappers:
        return []  # zapytanie ORM (także select_from(Model)) – filtr firmy działa
    names = _tenant_table_names()
    return sorted({t.name for t in find_tables(state.statement, include_aliases=True, include_crud=True)
                   if getattr(t, "name", None) in names})


@event.listens_for(Session, "do_orm_execute")
def _filter_by_tenant(state: ORMExecuteState) -> None:
    if not (state.is_select or state.is_update or state.is_delete):
        return
    tid = state.session.info.get("tenant_id")
    if tid == ALL:
        return
    core = _core_tenant_tables(state)
    if core:
        raise TenantContextError(f"Zapytanie Core o dane firm ({', '.join(core)}) omija filtr firmy – "
                                 "użyj zapytania ORM (select(Model)) albo all_tenants() w narzędziu operatora")
    if tid is None:
        if _touches_tenant_data(state):
            raise TenantContextError("Zapytanie o dane firmy bez wybranej firmy")
        return
    state.statement = state.statement.options(
        with_loader_criteria(TenantMixin, lambda cls: cls.tenant_id == tid, include_aliases=True),
        with_loader_criteria(AuditLog, AuditLog.tenant_id == tid, include_aliases=True),
    )


@event.listens_for(Session, "before_flush")
def _stamp_tenant(session: Session, _ctx, _instances) -> None:
    tid = session.info.get("tenant_id")
    for obj in list(session.new) + list(session.dirty):
        if not isinstance(obj, (TenantMixin, AuditLog)):
            continue
        if obj.tenant_id is None:
            if tid in (None, ALL):
                if isinstance(obj, AuditLog):
                    continue  # zdarzenie konta bez firmy (np. logowanie)
                raise TenantContextError(f"Zapis {type(obj).__name__} bez wybranej firmy")
            obj.tenant_id = tid
        elif tid not in (None, ALL) and obj.tenant_id != tid:
            raise TenantContextError(f"Próba zapisu {type(obj).__name__} innej firmy")
