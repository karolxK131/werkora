"""Werkora (wspólna baza, faza 2): firma bieżącego żądania w ustawieniach transakcji PostgreSQL.

Polityki RLS (migracja 0012_werkora_rls) wpuszczają tylko wiersze firmy z ``app.company_id``; ``app.tenant_id``
(ta sama zmienna co w Wycenach) pozwala odnaleźć firmę Czasu pracy po firmie Werkory. Wartości trzymamy
w ``session.info`` i przepisujemy do ``set_config(..., true)`` na początku każdej transakcji – po ``commit``
w trakcie żądania kontekst firmy zostaje. RLS ogranicza tylko rolę, która nie jest właścicielem tabel
(w Werkorze ``czas_app``); kod nadal sam filtruje po company_id – baza jest drugą, niezależną warstwą.
"""

from __future__ import annotations

import uuid

from sqlalchemy import event, text
from sqlalchemy.orm import Session

_SET = text("SELECT set_config('app.company_id', :c, true), set_config('app.tenant_id', :t, true)")


def _values(session: Session) -> dict:
    c, t = session.info.get("company_id"), session.info.get("tenant_id")
    return {"c": "" if c is None else str(int(c)), "t": "" if t is None else str(uuid.UUID(str(t)))}


@event.listens_for(Session, "after_begin")
def _after_begin(session: Session, _transaction, connection) -> None:
    if "company_id" in session.info or "tenant_id" in session.info:
        connection.execute(_SET, _values(session))


def set_context(db: Session, company_id: int | None = None, tenant_id: uuid.UUID | str | None = None) -> None:
    """Ustawia firmę (i opcjonalnie firmę Werkory) dla tej sesji bazy – od razu i w kolejnych transakcjach."""
    if company_id is not None:
        db.info["company_id"] = company_id
    if tenant_id is not None:
        db.info["tenant_id"] = tenant_id
    if db.in_transaction():
        db.connection().execute(_SET, _values(db))
