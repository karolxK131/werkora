"""Wybór kursu wg polityki firmy (CURRENCY_DESIGN.md §4.3).

Koszty pracy za miesiąc: ostatnia tabela NBP (A albo B – wg waluty) z datą ≤ ostatniego dnia miesiąca.
Brak kursu NBP → najnowszy kurs ręczny firmy z datą ≤ dnia odniesienia. PLN = 1 bez wiersza kursu.
Gdy w bazie nie ma kursu z ostatnich 14 dni, próbujemy dociągnąć tabele z NBP (raz na wywołanie).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from . import nbp
from .models import Currency, ExchangeRate

log = logging.getLogger(__name__)
LOOKBACK = timedelta(days=14)


@dataclass(frozen=True)
class RateInfo:
    currency: str
    rate: Decimal
    effective_date: date | None
    table_no: str | None
    source: str | None          # NBP / MANUAL / None (PLN)
    exchange_rate_id: int | None

    def as_dict(self) -> dict:
        return {"currency": self.currency, "rate": str(self.rate), "effective_date": self.effective_date,
                "table_no": self.table_no, "source": self.source}


PLN = RateInfo("PLN", Decimal(1), None, None, None, None)


def _lookup(db: Session, company_id: int, currency: str, ref: date, nbp_only: bool = False) -> ExchangeRate | None:
    stmt = select(ExchangeRate).where(ExchangeRate.currency == currency, ExchangeRate.rate_type == "mid",
                                      ExchangeRate.effective_date <= ref)
    nbp_row = db.scalar(stmt.where(ExchangeRate.source == "NBP").order_by(ExchangeRate.effective_date.desc())
                        .limit(1))
    if nbp_row is not None or nbp_only:
        return nbp_row
    return db.scalar(stmt.where(ExchangeRate.source == "MANUAL", ExchangeRate.company_id == company_id)
                     .order_by(ExchangeRate.effective_date.desc(), ExchangeRate.id.desc()).limit(1))


def rate_for(db: Session, company_id: int, currency: str, ref: date, fetch: bool = True) -> RateInfo | None:
    if currency == "PLN":
        return PLN
    row = _lookup(db, company_id, currency, ref, nbp_only=True)
    if (row is None or row.effective_date < ref - LOOKBACK) and fetch:
        cur = db.get(Currency, currency)
        if cur is not None and cur.nbp_table:
            try:
                nbp.store(db, nbp.fetch_tables(cur.nbp_table, ref - LOOKBACK, ref))
            except nbp.NBPError as e:
                log.warning("Nie udało się pobrać kursu %s na %s: %s", currency, ref, e)
        row = None
    if row is None:
        row = _lookup(db, company_id, currency, ref)
    if row is None:
        return None
    return RateInfo(currency, row.rate, row.effective_date, row.table_no, row.source, row.id)


def list_rates(db: Session, company_id: int, currency: str | None, date_from: date, date_to: date) -> list:
    stmt = select(ExchangeRate).where(ExchangeRate.effective_date.between(date_from, date_to),
                                      or_(ExchangeRate.company_id.is_(None), ExchangeRate.company_id == company_id))
    if currency:
        stmt = stmt.where(ExchangeRate.currency == currency)
    return list(db.scalars(stmt.order_by(ExchangeRate.effective_date.desc(), ExchangeRate.currency).limit(500)))
