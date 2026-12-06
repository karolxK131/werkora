from datetime import date, datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.audit import audit
from ..core.db import get_db
from ..core.security import require
from ..identity.models import User
from . import nbp, rates
from .models import Currency, ExchangeRate

router = APIRouter(prefix="/api/v1/currency", tags=["waluty"])


class CurrencyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    code: str
    name: str
    minor_units: int
    nbp_table: str | None
    active: bool


@router.get("/currencies", response_model=list[CurrencyOut])
def currencies(active_only: bool = True, _=Depends(require("authenticated")), db: Session = Depends(get_db)):
    q = select(Currency).order_by(Currency.code)
    if active_only:
        q = q.where(Currency.active.is_(True))
    return db.scalars(q).all()


class RateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    currency: str
    source: str
    nbp_table: str | None
    table_no: str | None
    effective_date: date
    rate: Decimal
    fetched_at: datetime
    note: str | None


class ManualRateIn(BaseModel):
    currency: str = Field(min_length=3, max_length=3)
    effective_date: date
    rate: Decimal = Field(gt=0, max_digits=14, decimal_places=6)
    note: str | None = Field(default=None, max_length=300)


class FetchIn(BaseModel):
    date_from: date
    date_to: date


@router.get("/rates", response_model=list[RateOut])
def list_rates(currency: str | None = Query(default=None, min_length=3, max_length=3),
               date_from: date | None = None, date_to: date | None = None,
               user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    """Kursy publiczne (NBP) i ręczne firmy – bez danych o wynagrodzeniach."""
    end = date_to or date.today()
    return rates.list_rates(db, user.company_id, currency, date_from or end - timedelta(days=45), end)


@router.post("/rates/manual", response_model=RateOut, status_code=201)
def add_manual(body: ManualRateIn, user: User = Depends(require("settings.manage")), db: Session = Depends(get_db)):
    """Kurs ręczny – waluta spoza tabel NBP albo awaria API. Oznaczany w raportach jako „ręczny”."""
    code = body.currency.upper()
    if code == "PLN" or db.get(Currency, code) is None:
        raise HTTPException(422, "Nieznana waluta")
    row = ExchangeRate(company_id=user.company_id, source="MANUAL", currency=code, rate_type="mid",
                       effective_date=body.effective_date, rate=body.rate, created_by=user.id, note=body.note)
    db.add(row)
    db.flush()
    audit(db, user, "manual_rate", "exchange_rate", row.id, currency=code, rate=str(body.rate),
          effective_date=body.effective_date.isoformat())
    db.commit()
    return row


@router.post("/rates/fetch")
def fetch(body: FetchIn, user: User = Depends(require("settings.manage")), db: Session = Depends(get_db)):
    """Pobranie tabel A i B z NBP za okres (najwyżej rok)."""
    if body.date_to < body.date_from or (body.date_to - body.date_from).days > 366:
        raise HTTPException(422, "Podaj okres do jednego roku")
    try:
        n = nbp.backfill(db, body.date_from, min(body.date_to, date.today()))
    except nbp.NBPError as e:
        raise HTTPException(502, f"Nie udało się pobrać kursów z NBP: {e}") from None
    audit(db, user, "fetch_rates", "exchange_rate", None, date_from=body.date_from.isoformat(),
          date_to=body.date_to.isoformat(), stored=n)
    db.commit()
    return {"stored": n}
