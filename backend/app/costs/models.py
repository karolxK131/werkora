"""Koszty pracy zamrożone przy blokadzie miesiąca (CURRENCY_DESIGN.md §5). Koszty niezamrożone liczymy
na bieżąco (nie są zapisywane). Dostęp do kwot: wyłącznie szef (D-06)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Date, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from ..core.columns import MONEY, RATE, TS, CompanyMixin, now
from ..core.db import Base

CATEGORIES = ("project", "internal", "other", "unallocated", "unassigned", "fixed", "additional")


class LaborCost(CompanyMixin, Base):
    __tablename__ = "labor_costs"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    employee_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("employees.id"), index=True)
    period_month: Mapped[date] = mapped_column(Date, index=True)
    project_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("projects.id"), index=True)
    category: Mapped[str] = mapped_column(String(12))
    minutes: Mapped[int] = mapped_column(Integer, default=0)
    pay_terms_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("pay_terms.id"))
    pay_kind: Mapped[str | None] = mapped_column(String(10))
    unit_rate: Mapped[Decimal | None] = mapped_column(RATE)
    default_rate: Mapped[bool] = mapped_column(Boolean, default=False)
    currency: Mapped[str] = mapped_column(String(3), ForeignKey("currencies.code"))
    amount: Mapped[Decimal] = mapped_column(MONEY)
    exchange_rate_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("exchange_rates.id"))
    rate_used: Mapped[Decimal] = mapped_column(Numeric(14, 6))     # kopia kursu (PLN = 1)
    rate_date: Mapped[date | None] = mapped_column(Date)
    rate_table_no: Mapped[str | None] = mapped_column(String(30))
    rate_source: Mapped[str | None] = mapped_column(String(10))
    amount_pln: Mapped[Decimal] = mapped_column(MONEY)
    employer_cost_pln: Mapped[Decimal | None] = mapped_column(MONEY)
    status: Mapped[str] = mapped_column(String(12), default="frozen")
    calc_version: Mapped[str] = mapped_column(String(20))
    frozen_at: Mapped[datetime] = mapped_column(TS, default=now)
    frozen_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))

    __table_args__ = (
        CheckConstraint("category IN ('project', 'internal', 'other', 'unallocated', 'unassigned', 'fixed', "
                        "'additional')", name="ck_labor_costs_category"),
        CheckConstraint("status IN ('frozen', 'superseded')", name="ck_labor_costs_status"),
        CheckConstraint("extract(day from period_month) = 1", name="ck_labor_costs_month"),
    )
