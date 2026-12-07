from __future__ import annotations

from datetime import date, time

from sqlalchemy import BigInteger, Date, ForeignKey, SmallInteger, String, Time
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.columns import TimestampMixin
from ..core.db import Base


class Company(TimestampMixin, Base):
    """Dane organizacji, oddzielone od kont i pracowników (przygotowanie do SaaS, ARCHITECTURE.md §6)."""

    __tablename__ = "companies"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    tax_id: Mapped[str | None] = mapped_column(String(20))
    address: Mapped[str | None] = mapped_column(String(500))
    timezone: Mapped[str] = mapped_column(String(64), default="Europe/Warsaw")
    report_currency: Mapped[str] = mapped_column(String(3), ForeignKey("currencies.code"), default="PLN")
    settings: Mapped[CompanySettings] = relationship(back_populates="company", uselist=False)


class CompanySettings(TimestampMixin, Base):
    """Ustawienia firmy – zamiast stałych w kodzie (unikamy globalnych założeń o firmie)."""

    __tablename__ = "company_settings"
    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"), primary_key=True)
    night_start: Mapped[time] = mapped_column(Time, default=time(22, 0))  # pora nocna: 8 h w przedziale 21–7
    default_settlement_months: Mapped[int] = mapped_column(SmallInteger, default=1)
    overtime_annual_limit_h: Mapped[int] = mapped_column(SmallInteger, default=150)
    fx_policy: Mapped[str] = mapped_column(String(40), default="last_table_before_period_end")
    company: Mapped[Company] = relationship(back_populates="settings")


class PublicHoliday(Base):
    """Święta ustawowe (globalne). Generowane przez org.holidays, edytowalne przez operatora."""

    __tablename__ = "public_holidays"
    date: Mapped[date] = mapped_column(Date, primary_key=True)
    country: Mapped[str] = mapped_column(String(2), primary_key=True, default="PL")
    name: Mapped[str] = mapped_column(String(100))
