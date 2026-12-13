from __future__ import annotations

import uuid
from datetime import date, datetime, time

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Time,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.columns import TS, CompanyMixin, TimestampMixin
from ..core.db import Base


class Company(TimestampMixin, Base):
    """Dane organizacji, oddzielone od kont i pracowników (przygotowanie do SaaS, ARCHITECTURE.md §6)."""

    __tablename__ = "companies"
    __table_args__ = (UniqueConstraint("tenant_id", name="uq_companies_tenant_id"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    tax_id: Mapped[str | None] = mapped_column(String(20))
    address: Mapped[str | None] = mapped_column(String(500))
    timezone: Mapped[str] = mapped_column(String(64), default="Europe/Warsaw")
    report_currency: Mapped[str] = mapped_column(String(3), ForeignKey("currencies.code"), default="PLN")
    # Werkora: firma platformy (public.tenants.id) – jedna instalacja Czasu pracy obsługuje wiele firm
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    settings: Mapped[CompanySettings] = relationship(back_populates="company", uselist=False)


class CompanySettings(TimestampMixin, Base):
    """Ustawienia firmy – zamiast stałych w kodzie (unikamy globalnych założeń o firmie)."""

    __tablename__ = "company_settings"
    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"), primary_key=True)
    night_start: Mapped[time] = mapped_column(Time, default=time(22, 0))  # pora nocna: 8 h w przedziale 21–7
    default_settlement_months: Mapped[int] = mapped_column(SmallInteger, default=1)
    overtime_annual_limit_h: Mapped[int] = mapped_column(SmallInteger, default=150)
    fx_policy: Mapped[str] = mapped_column(String(40), default="last_table_before_period_end")
    # D-07: pełny podział godzin na projekty przy wysyłce karty (dla członków projektów)
    require_full_allocation: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    company: Mapped[Company] = relationship(back_populates="settings")


class PublicHoliday(Base):
    """Święta ustawowe (globalne). Generowane przez org.holidays, edytowalne przez operatora."""

    __tablename__ = "public_holidays"
    date: Mapped[date] = mapped_column(Date, primary_key=True)
    country: Mapped[str] = mapped_column(String(2), primary_key=True, default="PL")
    name: Mapped[str] = mapped_column(String(100))


class Team(CompanyMixin, TimestampMixin, Base):
    __tablename__ = "teams"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    manager_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    archived_at: Mapped[datetime | None] = mapped_column(TS)
    __table_args__ = (UniqueConstraint("company_id", "name", name="uq_teams_company_name"),)


class Position(CompanyMixin, TimestampMixin, Base):
    __tablename__ = "positions"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    archived_at: Mapped[datetime | None] = mapped_column(TS)
    __table_args__ = (UniqueConstraint("company_id", "name", name="uq_positions_company_name"),)


class WorkSchedule(CompanyMixin, TimestampMixin, Base):
    """Wzorzec tygodnia pracy (nie grafik dzienny). Podpowiedź w karcie czasu i podstawa normy dobowej."""

    __tablename__ = "work_schedules"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    daily_norm_min: Mapped[int] = mapped_column(Integer, default=480)
    archived_at: Mapped[datetime | None] = mapped_column(TS)
    days: Mapped[list[WorkScheduleDay]] = relationship(
        back_populates="schedule", cascade="all, delete-orphan", order_by="WorkScheduleDay.day_index")
    __table_args__ = (UniqueConstraint("company_id", "name", name="uq_work_schedules_company_name"),
                      CheckConstraint("daily_norm_min BETWEEN 1 AND 720", name="ck_work_schedules_norm"))


class WorkScheduleDay(Base):
    __tablename__ = "work_schedule_days"
    schedule_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("work_schedules.id", ondelete="CASCADE"),
                                             primary_key=True)
    day_index: Mapped[int] = mapped_column(SmallInteger, primary_key=True)  # 0 = poniedziałek … 6 = niedziela
    is_working: Mapped[bool] = mapped_column(Boolean, default=False)
    start_time: Mapped[time | None] = mapped_column(Time)
    end_time: Mapped[time | None] = mapped_column(Time)
    break_min: Mapped[int] = mapped_column(Integer, default=0)
    schedule: Mapped[WorkSchedule] = relationship(back_populates="days")
    __table_args__ = (CheckConstraint("day_index BETWEEN 0 AND 6", name="ck_wsd_day"),
                      CheckConstraint("NOT is_working OR (start_time IS NOT NULL AND end_time IS NOT NULL)",
                                      name="ck_wsd_hours"))
