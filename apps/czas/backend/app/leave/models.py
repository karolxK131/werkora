"""Urlopy i nieobecności (DATABASE_SCHEMA.md §6).

Saldo = wymiar + przeniesienie + korekta − dni z wniosków zatwierdzonych; liczone, nie przechowywane.
Zatwierdzony wniosek wstawia dni nieobecności do kart czasu (tylko do odczytu dla pracownika).
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.columns import TS, CompanyMixin, TimestampMixin
from ..core.db import Base

REQUEST_STATUSES = ("submitted", "approved", "rejected", "cancelled")
TIMESHEET_DAY_TYPES = ("leave", "sick", "absence_excused", "absence_unexcused")


class LeaveType(CompanyMixin, Base):
    __tablename__ = "leave_types"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    code: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(120))
    applies_to: Mapped[list[str]] = mapped_column(ARRAY(String(3)))      # rodzaje umów, np. {UOP}
    paid: Mapped[bool] = mapped_column(Boolean, default=True)              # informacyjnie
    has_entitlement: Mapped[bool] = mapped_column(Boolean, default=False)  # roczny wymiar i saldo
    consumes_type_code: Mapped[str | None] = mapped_column(String(30))    # na żądanie → wypoczynkowy
    annual_limit_days: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=True)
    requires_document: Mapped[bool] = mapped_column(Boolean, default=False)
    staff_only: Mapped[bool] = mapped_column(Boolean, default=False)       # wpisują kadry (choroba itp.)
    timesheet_day_type: Mapped[str] = mapped_column(String(20), default="leave")
    sort_order: Mapped[int] = mapped_column(SmallInteger, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    __table_args__ = (
        UniqueConstraint("company_id", "code", name="uq_leave_types_code"),
        CheckConstraint("timesheet_day_type IN ('leave', 'sick', 'absence_excused', 'absence_unexcused')",
                        name="ck_leave_types_day_type"),
    )


class LeaveEntitlement(CompanyMixin, TimestampMixin, Base):
    __tablename__ = "leave_entitlements"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    employee_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    leave_type_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("leave_types.id"))
    year: Mapped[int] = mapped_column(SmallInteger)
    entitled_minutes: Mapped[int] = mapped_column(Integer, default=0)
    carried_over_minutes: Mapped[int] = mapped_column(Integer, default=0)
    adjustment_minutes: Mapped[int] = mapped_column(Integer, default=0)
    adjustment_reason: Mapped[str | None] = mapped_column(String(500))
    calculation: Mapped[dict] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(12), default="calculated")
    confirmed_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    confirmed_at: Mapped[datetime | None] = mapped_column(TS)

    __table_args__ = (
        UniqueConstraint("company_id", "employee_id", "leave_type_id", "year", name="uq_leave_entitlements"),
        CheckConstraint("status IN ('calculated', 'confirmed')", name="ck_leave_entitlements_status"),
        CheckConstraint("adjustment_minutes = 0 OR adjustment_reason IS NOT NULL",
                        name="ck_leave_entitlements_reason"),
    )


class LeaveRequest(CompanyMixin, TimestampMixin, Base):
    __tablename__ = "leave_requests"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    employee_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("employees.id"), index=True)
    leave_type_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("leave_types.id"))
    date_from: Mapped[date] = mapped_column(Date)
    date_to: Mapped[date] = mapped_column(Date)
    partial_minutes: Mapped[int | None] = mapped_column(Integer)
    total_minutes: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(12), default="submitted")
    reason: Mapped[str | None] = mapped_column(String(1000))
    decision_comment: Mapped[str | None] = mapped_column(String(1000))
    decided_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(TS)
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))

    leave_type: Mapped[LeaveType] = relationship()
    days: Mapped[list[LeaveRequestDay]] = relationship(
        back_populates="request", order_by="LeaveRequestDay.work_date", cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint("date_to >= date_from", name="ck_leave_requests_dates"),
        CheckConstraint("status IN ('submitted', 'approved', 'rejected', 'cancelled')",
                        name="ck_leave_requests_status"),
        CheckConstraint("status <> 'rejected' OR decision_comment IS NOT NULL", name="ck_leave_requests_comment"),
        CheckConstraint("partial_minutes IS NULL OR (partial_minutes > 0 AND date_from = date_to)",
                        name="ck_leave_requests_partial"),
    )


class LeaveRequestDay(CompanyMixin, Base):
    __tablename__ = "leave_request_days"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    leave_request_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("leave_requests.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("employees.id"))
    work_date: Mapped[date] = mapped_column(Date)
    minutes: Mapped[int] = mapped_column(Integer)

    request: Mapped[LeaveRequest] = relationship(back_populates="days")

    __table_args__ = (
        UniqueConstraint("leave_request_id", "work_date", name="uq_leave_request_days"),
        CheckConstraint("minutes > 0", name="ck_leave_request_days_minutes"),
    )
