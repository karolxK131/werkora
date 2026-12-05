"""Wspólne typy kolumn i mixiny modeli (DATABASE_SCHEMA.md §0)."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Numeric
from sqlalchemy.orm import Mapped, declared_attr, mapped_column

MONEY = Numeric(14, 2)   # kwoty
RATE = Numeric(14, 4)    # stawki
FX = Numeric(12, 6)      # kursy walut
FTE = Numeric(5, 4)      # wymiar etatu
TS = DateTime(timezone=True)  # znaczniki zdarzeń – timestamptz (UTC)


def now() -> datetime:
    return datetime.now(UTC)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(TS, default=now)
    updated_at: Mapped[datetime] = mapped_column(TS, default=now, onupdate=now)


class CompanyMixin:
    """Dane należące do firmy (ADR-02): company_id od pierwszej migracji, bez RLS.
    Serwisy zawsze filtrują po company_id z kontekstu użytkownika."""

    @declared_attr
    def company_id(cls) -> Mapped[int]:
        return mapped_column(BigInteger, ForeignKey("companies.id"), index=True)
