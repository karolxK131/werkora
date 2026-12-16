"""Warunki wynagrodzenia z datą obowiązywania (CURRENCY_DESIGN.md §2). Dostęp tylko dla szefa (D-06)."""

from __future__ import annotations

from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.audit import audit
from ..currency.models import Currency
from ..employees.models import Employee
from ..employees.service import today
from ..identity.models import User
from .models import UNITS, PayTerms


def list_pay(db: Session, e: Employee) -> list[PayTerms]:
    return list(db.scalars(select(PayTerms).where(PayTerms.employee_id == e.id)
                           .order_by(PayTerms.component, PayTerms.valid_from)))


def add_pay(db: Session, actor: User, e: Employee, p) -> PayTerms:
    from ..worktime import periods

    periods.check_open_from(db, e.company_id, p.valid_from, "Zmiana stawki")  # B11: blokada chroni stawki
    cur = db.get(Currency, p.currency)
    if cur is None or not cur.active:
        raise HTTPException(422, f"Waluta {p.currency} jest nieaktywna lub nieznana")
    if p.valid_from < e.cooperation_start or (e.cooperation_end and p.valid_from > e.cooperation_end):
        raise HTTPException(422, "Data obowiązywania poza okresem współpracy")
    if p.component == "base":
        bases = [x for x in list_pay(db, e) if x.component == "base" and x.status in ("active", "superseded")]
        if any(x.valid_from >= p.valid_from for x in bases):
            raise HTTPException(409, "Istnieje stawka od tej lub późniejszej daty – najpierw anuluj zaplanowaną zmianę")
        prev = bases[-1] if bases else None
        if prev is not None and (prev.valid_to is None or prev.valid_to >= p.valid_from):
            prev.valid_to = p.valid_from - timedelta(days=1)
            prev.status = "superseded"
            db.flush()
    row = PayTerms(company_id=actor.company_id, employee_id=e.id, unit=UNITS[p.pay_kind], status="active",
                   created_by=actor.id, **p.model_dump())
    if p.component == "base" and e.cooperation_end:
        row.valid_to = e.cooperation_end
    db.add(row)
    db.flush()
    audit(db, actor, "add_pay", "pay_terms", e.id, pay_id=row.id, component=p.component, pay_kind=p.pay_kind,
          amount=str(p.amount), currency=p.currency, valid_from=str(p.valid_from))
    return row


def cancel_pay(db: Session, actor: User, e: Employee, pay_id: int, reason: str | None = None) -> None:
    """Anulowanie stawki. Przyszłą – zawsze; już obowiązującą (błędnie wpisaną wstecz) – dopóki żaden miesiąc
    od jej daty nie jest zablokowany; ślad w dzienniku zmian z kwotą, datą i powodem (B10)."""
    from ..worktime import periods

    row = db.get(PayTerms, pay_id)
    if row is None or row.employee_id != e.id or row.status in ("cancelled",):
        raise HTTPException(404, "Nie znaleziono warunków wynagrodzenia")
    retroactive = row.valid_from <= today()
    if retroactive:
        periods.check_open_from(db, e.company_id, row.valid_from, "Anulowanie stawki")
        reason = (reason or "").strip()
        if len(reason) < 3:
            raise HTTPException(422, "Anulowanie stawki, która już obowiązuje, wymaga podania powodu")
    if row.component == "base":
        later = [x for x in list_pay(db, e) if x.component == "base" and x.status in ("active", "superseded")
                 and x.valid_from > row.valid_from]
        if later:
            raise HTTPException(409, "Najpierw anuluj późniejszą zmianę stawki")
    row.status = "cancelled"
    if row.component == "base":
        prev = [x for x in list_pay(db, e) if x.component == "base" and x.status == "superseded"
                and x.valid_to == row.valid_from - timedelta(days=1)]
        db.flush()
        for x in prev:
            x.valid_to, x.status = e.cooperation_end, "active"
    audit(db, actor, "cancel_pay", "pay_terms", e.id, pay_id=row.id, component=row.component, pay_kind=row.pay_kind,
          amount=str(row.amount), currency=row.currency, valid_from=str(row.valid_from),
          retroactive=retroactive, reason=reason or None)
