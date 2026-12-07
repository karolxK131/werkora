from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..core.columns import TS, now
from ..core.db import Base


class Currency(Base):
    """Waluty ISO 4217 (globalne). Kursy NBP – etap 7 (CURRENCY_DESIGN.md)."""

    __tablename__ = "currencies"
    code: Mapped[str] = mapped_column(String(3), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    minor_units: Mapped[int] = mapped_column(SmallInteger, default=2)
    nbp_table: Mapped[str | None] = mapped_column(String(1))  # 'A' / 'B' / None (tylko kurs ręczny)
    active: Mapped[bool] = mapped_column(Boolean, default=False)


RATE_SOURCES = ("NBP", "MANUAL")


class ExchangeRate(Base):
    """Kurs waluty do PLN z pełnym pochodzeniem (CURRENCY_DESIGN.md §4). Wiersz nigdy nie jest zmieniany –
    zamrożone koszty wskazują konkretny wiersz i trzymają kopię kursu.

    NBP: globalne (company_id NULL). Kurs ręczny (MANUAL): wpisany przez firmę, gdy waluty nie ma w tabelach
    albo API NBP nie działa – oznaczony w raportach."""

    __tablename__ = "exchange_rates"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    company_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("companies.id"), index=True)
    source: Mapped[str] = mapped_column(String(10), default="NBP")
    nbp_table: Mapped[str | None] = mapped_column(String(1))
    table_no: Mapped[str | None] = mapped_column(String(30))
    currency: Mapped[str] = mapped_column(String(3), ForeignKey("currencies.code"))
    rate_type: Mapped[str] = mapped_column(String(4), default="mid")
    effective_date: Mapped[date] = mapped_column(Date)
    rate: Mapped[Decimal] = mapped_column(Numeric(14, 6))
    fetched_at: Mapped[datetime] = mapped_column(TS, default=now)
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    note: Mapped[str | None] = mapped_column(String(300))

    __table_args__ = (
        CheckConstraint("source IN ('NBP', 'MANUAL')", name="ck_exchange_rates_source"),
        CheckConstraint("rate > 0", name="ck_exchange_rates_rate"),
        CheckConstraint("(source = 'NBP') = (company_id IS NULL)", name="ck_exchange_rates_company"),
        UniqueConstraint("source", "nbp_table", "currency", "rate_type", "effective_date", "company_id",
                         name="uq_exchange_rates", postgresql_nulls_not_distinct=True),
        Index("ix_exchange_rates_lookup", "currency", "effective_date"),
    )
