"""Warunki wynagrodzenia w czasie (CURRENCY_DESIGN.md §2). Dostęp: wyłącznie szef (D-06)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import BigInteger, CheckConstraint, Date, ForeignKey, Numeric, String, text
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..core.columns import RATE, TS, CompanyMixin
from ..core.db import Base

COMPONENTS = ("base", "fixed", "additional")
PAY_KINDS = ("hourly", "monthly", "daily", "lump_sum")
UNITS = {"hourly": "hour", "monthly": "month", "daily": "day", "lump_sum": "one_time"}
STATUSES = ("draft", "active", "superseded", "cancelled")


def _in(col: str, values) -> str:
    return f"{col} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


class PayTerms(CompanyMixin, Base):
    __tablename__ = "pay_terms"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    employee_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    component: Mapped[str] = mapped_column(String(12), default="base")
    pay_kind: Mapped[str] = mapped_column(String(10))
    unit: Mapped[str] = mapped_column(String(10))
    amount: Mapped[Decimal] = mapped_column(RATE)
    currency: Mapped[str] = mapped_column(String(3), ForeignKey("currencies.code"))
    # D-05: stawka godzinowa kosztu ustawiana przez pracodawcę (dla pensji miesięcznej / dziennej)
    cost_hourly_rate: Mapped[Decimal | None] = mapped_column(RATE)
    # szacunkowy mnożnik kosztu pracodawcy – wpisywany ręcznie, system nie liczy składek
    employer_cost_factor: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))
    valid_from: Mapped[date] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(12), default="active")
    label: Mapped[str | None] = mapped_column(String(200))
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(TS, server_default=text("now()"))

    __table_args__ = (
        CheckConstraint(_in("component", COMPONENTS), name="ck_pay_component"),
        CheckConstraint(_in("pay_kind", PAY_KINDS), name="ck_pay_kind"),
        CheckConstraint(_in("status", STATUSES), name="ck_pay_status"),
        CheckConstraint("amount >= 0", name="ck_pay_amount"),
        CheckConstraint("cost_hourly_rate IS NULL OR cost_hourly_rate >= 0", name="ck_pay_cost_rate"),
        CheckConstraint("employer_cost_factor IS NULL OR employer_cost_factor BETWEEN 1 AND 5",
                        name="ck_pay_factor"),
        CheckConstraint("valid_to IS NULL OR valid_to >= valid_from", name="ck_pay_dates"),
        # dokładnie jedna podstawa wynagrodzenia w danym dniu
        ExcludeConstraint(
            ("employee_id", "="),
            (text("daterange(valid_from, valid_to, '[]')"), "&&"),
            name="ex_pay_base_no_overlap", using="gist",
            where=text("component = 'base' AND status IN ('active', 'superseded')"),
        ),
    )
