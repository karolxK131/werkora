"""Kontekst firmy (etap 3, E3-03): jedno miejsce, które pilnuje izolacji danych w aplikacji.

* Każda sesja bazy ma w ``session.info`` aktywną firmę (``tenant_id``) – ustawianą przy uwierzytelnieniu
  żądania (app.auth.current_user) albo jawnie w skryptach (``use_tenant``).
* Każde zapytanie ORM o dane firmy (klasy z ``TenantMixin``) dostaje automatycznie warunek
  ``tenant_id = <aktywna firma>`` – także zapytania z ``db.get``, relacje i zapytania zliczające.
* Zapytanie o dane firmy bez ustawionej firmy kończy się błędem (zamiast zwrócić dane wszystkich firm).
  Jedyny wyjątek to świadome ``all_tenants(session)`` w narzędziach operatora i migracjach danych.
* Nowe obiekty dostają tenant_id aktywnej firmy; próba zapisu obiektu innej firmy = błąd.

Drugą, niezależną warstwą w PostgreSQL będzie Row-Level Security (etap 3b).
"""

from __future__ import annotations

import uuid
from contextlib import contextmanager

from sqlalchemy import event
from sqlalchemy.orm import ORMExecuteState, Session, with_loader_criteria

from .models import AuditLog, TenantMixin

ALL = "__all_tenants__"


class TenantContextError(RuntimeError):
    pass


def set_tenant(session: Session, tenant_id: uuid.UUID | str | None) -> None:
    session.info["tenant_id"] = uuid.UUID(str(tenant_id)) if tenant_id else None


def current_tenant(session: Session) -> uuid.UUID | None:
    t = session.info.get("tenant_id")
    return None if t in (None, ALL) else t


@contextmanager
def use_tenant(session: Session, tenant_id):
    prev = session.info.get("tenant_id")
    set_tenant(session, tenant_id)
    try:
        yield
    finally:
        session.info["tenant_id"] = prev


@contextmanager
def all_tenants(session: Session):
    """Bez filtra firmy – tylko narzędzia operatora, migracje danych i testy."""
    prev = session.info.get("tenant_id")
    session.info["tenant_id"] = ALL
    try:
        yield
    finally:
        session.info["tenant_id"] = prev


def _touches_tenant_data(state: ORMExecuteState) -> bool:
    for m in state.all_mappers:
        if issubclass(m.class_, TenantMixin) or m.class_ is AuditLog:
            return True
    return False


@event.listens_for(Session, "do_orm_execute")
def _filter_by_tenant(state: ORMExecuteState) -> None:
    if not (state.is_select or state.is_update or state.is_delete):
        return
    tid = state.session.info.get("tenant_id")
    if tid == ALL:
        return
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
