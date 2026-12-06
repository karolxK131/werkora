"""Tygodniowe karty czasu pracy (DATABASE_SCHEMA.md §5).

Ten sam dzień pracownika może być tylko w jednej karcie (UNIQUE company, employee, work_date), więc
godzin nie da się rozliczyć dwa razy. Każda zmiana statusu i korekta zostawia rewizję z migawką.
Czas projektowy (time_allocations, 4b), blokady miesięcy i miesięczna ewidencja (4c).
"""

from __future__ import annotations

from datetime import date, datetime, time

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.columns import TS, CompanyMixin, TimestampMixin, now
from ..core.db import Base
from .rules import DAY_TYPES, WORK_TYPES

STATUSES = ("draft", "submitted", "approved", "rejected", "locked")
REJECTION_TYPES = ("rejected", "correction_requested")


def _in(col: str, values: tuple[str, ...]) -> str:
    return f"{col} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


class Timesheet(CompanyMixin, TimestampMixin, Base):
    __tablename__ = "timesheets"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    employee_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("employees.id"), index=True)
    week_start: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(12), default="draft")
    submitted_at: Mapped[datetime | None] = mapped_column(TS)
    approved_at: Mapped[datetime | None] = mapped_column(TS)
    approved_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    rejected_at: Mapped[datetime | None] = mapped_column(TS)
    rejected_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    rejection_reason: Mapped[str | None] = mapped_column(String(1000))
    rejection_type: Mapped[str | None] = mapped_column(String(25))
    employee_comment: Mapped[str | None] = mapped_column(String(1000))
    version: Mapped[int] = mapped_column(Integer, default=1)
    total_minutes: Mapped[int] = mapped_column(Integer, default=0)
    warnings_count: Mapped[int] = mapped_column(Integer, default=0)

    days: Mapped[list[TimesheetDay]] = relationship(
        back_populates="timesheet", order_by="TimesheetDay.work_date", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("company_id", "employee_id", "week_start", name="uq_timesheets_week"),
        CheckConstraint("extract(isodow from week_start) = 1", name="ck_timesheets_monday"),
        CheckConstraint(_in("status", STATUSES), name="ck_timesheets_status"),
        CheckConstraint("status <> 'rejected' OR rejection_reason IS NOT NULL", name="ck_timesheets_reason"),
        CheckConstraint("rejection_type IS NULL OR " + _in("rejection_type", REJECTION_TYPES),
                        name="ck_timesheets_rejection_type"),
    )


class TimesheetDay(CompanyMixin, Base):
    __tablename__ = "timesheet_days"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    timesheet_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("timesheets.id", ondelete="CASCADE"),
                                              index=True)
    employee_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("employees.id"))
    work_date: Mapped[date] = mapped_column(Date)
    day_type: Mapped[str] = mapped_column(String(20))
    start_time: Mapped[time | None] = mapped_column(Time)
    end_time: Mapped[time | None] = mapped_column(Time)
    break_minutes: Mapped[int] = mapped_column(Integer, default=0)
    worked_minutes: Mapped[int] = mapped_column(Integer, default=0)   # zawsze wyliczane przez serwer
    night_minutes: Mapped[int] = mapped_column(Integer, default=0)
    comment: Mapped[str | None] = mapped_column(String(500))
    # dzień nieobecności z zatwierdzonego wniosku urlopowego – tylko do odczytu w karcie
    leave_request_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("leave_requests.id", ondelete="SET NULL", name="fk_timesheet_days_leave_request_id"),
        index=True)

    timesheet: Mapped[Timesheet] = relationship(back_populates="days")
    allocations: Mapped[list[TimeAllocation]] = relationship(
        back_populates="day", order_by="TimeAllocation.id", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("company_id", "employee_id", "work_date", name="uq_timesheet_days_employee_date"),
        CheckConstraint(_in("day_type", DAY_TYPES), name="ck_timesheet_days_type"),
        CheckConstraint(
            f"({_in('day_type', WORK_TYPES)} AND start_time IS NOT NULL AND end_time IS NOT NULL) OR "
            f"(NOT {_in('day_type', WORK_TYPES)} AND start_time IS NULL AND end_time IS NULL)",
            name="ck_timesheet_days_hours"),
        CheckConstraint("break_minutes >= 0 AND worked_minutes >= 0 AND night_minutes >= 0",
                        name="ck_timesheet_days_minutes"),
    )


ALLOCATION_CATEGORIES = ("project", "internal", "other")


class TimeAllocation(CompanyMixin, Base):
    """Czas projektowy: podział dnia pracy z karty (suma ≤ czas pracy dnia – pilnuje serwis)."""
    __tablename__ = "time_allocations"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    timesheet_day_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("timesheet_days.id", ondelete="CASCADE"), index=True)
    category: Mapped[str] = mapped_column(String(10), default="project")
    project_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("projects.id"), index=True)
    minutes: Mapped[int] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(String(300))

    day: Mapped[TimesheetDay] = relationship(back_populates="allocations")

    __table_args__ = (
        UniqueConstraint("timesheet_day_id", "category", "project_id", name="uq_time_allocations_row",
                         postgresql_nulls_not_distinct=True),
        CheckConstraint("category IN ('project', 'internal', 'other')", name="ck_time_allocations_category"),
        CheckConstraint("(category = 'project') = (project_id IS NOT NULL)", name="ck_time_allocations_project"),
        CheckConstraint("minutes > 0", name="ck_time_allocations_minutes"),
    )


class TimesheetRevision(CompanyMixin, Base):
    __tablename__ = "timesheet_revisions"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    timesheet_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("timesheets.id", ondelete="CASCADE"),
                                              index=True)
    revision_no: Mapped[int] = mapped_column(Integer)
    changed_at: Mapped[datetime] = mapped_column(TS, default=now)
    changed_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str | None] = mapped_column(Text)
    status_before: Mapped[str | None] = mapped_column(String(12))
    status_after: Mapped[str] = mapped_column(String(12))
    snapshot: Mapped[dict] = mapped_column(JSONB)   # dni karty PRZED zmianą

    __table_args__ = (
        UniqueConstraint("timesheet_id", "revision_no", name="uq_timesheet_revisions_no"),
        CheckConstraint("action <> 'correct' OR reason IS NOT NULL", name="ck_timesheet_revisions_reason"),
    )


class PeriodLock(CompanyMixin, Base):
    """Blokada miesiąca (etap 4c). Odblokowanie zostawia wiersz z powodem; ponowna blokada = nowy wiersz."""
    __tablename__ = "period_locks"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    period_month: Mapped[date] = mapped_column(Date)
    locked_at: Mapped[datetime] = mapped_column(TS, default=now)
    locked_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    unlocked_at: Mapped[datetime | None] = mapped_column(TS)
    unlocked_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    unlock_reason: Mapped[str | None] = mapped_column(String(1000))

    __table_args__ = (
        CheckConstraint("extract(day from period_month) = 1", name="ck_period_locks_month"),
        CheckConstraint("unlocked_at IS NULL OR unlock_reason IS NOT NULL", name="ck_period_locks_reason"),
        Index("uq_period_locks_active", "company_id", "period_month", unique=True,
              postgresql_where=text("unlocked_at IS NULL")),
    )


RECORD_STATUSES = ("generated", "confirmed", "superseded")


class MonthlyTimeRecord(CompanyMixin, Base):
    """Miesięczna ewidencja czasu pracy – migawka wygenerowana przy blokadzie miesiąca."""
    __tablename__ = "monthly_time_records"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    employee_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("employees.id"), index=True)
    period_month: Mapped[date] = mapped_column(Date)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(12), default="generated")
    employment_terms_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("employment_terms.id"))
    contract_type: Mapped[str] = mapped_column(String(3))
    working_time_system: Mapped[str | None] = mapped_column(String(20))
    fte: Mapped[float | None] = mapped_column(Numeric(4, 3))
    norm_minutes: Mapped[int | None] = mapped_column(Integer)
    worked_minutes: Mapped[int] = mapped_column(Integer, default=0)
    night_minutes: Mapped[int] = mapped_column(Integer, default=0)
    sunday_minutes: Mapped[int] = mapped_column(Integer, default=0)
    holiday_minutes: Mapped[int] = mapped_column(Integer, default=0)
    overtime_daily_minutes: Mapped[int] = mapped_column(Integer, default=0)
    overtime_weekly_minutes: Mapped[int] = mapped_column(Integer, default=0)
    overtime_50_minutes: Mapped[int] = mapped_column(Integer, default=0)
    overtime_100_minutes: Mapped[int] = mapped_column(Integer, default=0)
    absence_minutes: Mapped[int] = mapped_column(Integer, default=0)
    totals: Mapped[dict] = mapped_column(JSONB)
    days: Mapped[list] = mapped_column(JSONB)
    warnings: Mapped[list] = mapped_column(JSONB)
    rules_version: Mapped[str] = mapped_column(String(20))
    generated_at: Mapped[datetime] = mapped_column(TS, default=now)
    generated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    confirmed_at: Mapped[datetime | None] = mapped_column(TS)
    confirmed_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))

    __table_args__ = (
        UniqueConstraint("company_id", "employee_id", "period_month", "revision", name="uq_monthly_records_rev"),
        CheckConstraint(_in("status", RECORD_STATUSES), name="ck_monthly_records_status"),
        CheckConstraint("extract(day from period_month) = 1", name="ck_monthly_records_month"),
        Index("uq_monthly_records_current", "company_id", "employee_id", "period_month", unique=True,
              postgresql_where=text("status <> 'superseded'")),
    )
