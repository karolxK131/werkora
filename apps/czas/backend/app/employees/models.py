"""Kartoteka pracownika i warunki współpracy w czasie (DATABASE_SCHEMA.md §3).

Zasada: nie nadpisujemy historii. Zmiana umowy, etatu, zespołu, przełożonego czy harmonogramu = nowy wiersz
`employment_terms` z datą obowiązywania; poprzedni dostaje `valid_to`. Baza wymusza brak nakładania okresów
(EXCLUDE … daterange && – rozszerzenie btree_gist).
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.columns import FTE, TS, CompanyMixin, TimestampMixin
from ..core.db import Base

CONTRACT_TYPES = ("UOP", "UZ", "UOD", "B2B")
MVP_CONTRACT_TYPES = ("UOP", "UZ")  # D-08: firma ma umowy o pracę i zlecenia
WORKING_TIME_SYSTEMS = ("podstawowy", "rownowazny", "zadaniowy", "ruchomy", "brak")
LEAVE_POLICIES = ("kodeks", "umowna", "brak")


def _in(col: str, values: tuple[str, ...]) -> str:
    return f"{col} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


class Employee(CompanyMixin, TimestampMixin, Base):
    __tablename__ = "employees"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    employee_no: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(40))
    address_street: Mapped[str | None] = mapped_column(String(200))
    address_postal_code: Mapped[str | None] = mapped_column(String(10))
    address_city: Mapped[str | None] = mapped_column(String(100))
    address_country: Mapped[str] = mapped_column(String(2), default="PL")
    cooperation_start: Mapped[date] = mapped_column(Date)
    cooperation_end: Mapped[date | None] = mapped_column(Date)
    # staż z poprzednich okresów i nauki – do wymiaru urlopu (etap 5); wpisują kadry
    prior_seniority_months: Mapped[int] = mapped_column(Integer, default=0)
    education_seniority_months: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[str | None] = mapped_column(Text)
    archived_at: Mapped[datetime | None] = mapped_column(TS)

    terms: Mapped[list[EmploymentTerms]] = relationship(
        back_populates="employee", order_by="EmploymentTerms.valid_from", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("company_id", "employee_no", name="uq_employees_company_no"),
        CheckConstraint("cooperation_end IS NULL OR cooperation_end >= cooperation_start", name="ck_employees_dates"),
        CheckConstraint("prior_seniority_months >= 0 AND education_seniority_months >= 0",
                        name="ck_employees_seniority"),
    )

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"

    def status_on(self, day: date) -> str:
        if self.cooperation_start > day:
            return "planned"
        if self.cooperation_end is not None and self.cooperation_end < day:
            return "ended"
        return "active"


class EmploymentTerms(CompanyMixin, Base):
    __tablename__ = "employment_terms"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    employee_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    valid_from: Mapped[date] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    contract_type: Mapped[str] = mapped_column(String(3))
    contract_subtype: Mapped[str | None] = mapped_column(String(40))
    fte: Mapped[float] = mapped_column(FTE, default=1)
    working_time_system: Mapped[str] = mapped_column(String(20), default="podstawowy")
    settlement_months: Mapped[int] = mapped_column(SmallInteger, default=1)
    schedule_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("work_schedules.id"))
    position_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("positions.id"))
    team_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("teams.id"), index=True)
    manager_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"), index=True)
    requires_formal_record: Mapped[bool] = mapped_column(Boolean, default=True)
    leave_policy: Mapped[str] = mapped_column(String(10), default="kodeks")
    contractual_leave_days: Mapped[int | None] = mapped_column(SmallInteger)
    change_reason: Mapped[str | None] = mapped_column(String(300))
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(TS, server_default=text("now()"))

    employee: Mapped[Employee] = relationship(back_populates="terms")

    __table_args__ = (
        CheckConstraint("valid_to IS NULL OR valid_to >= valid_from", name="ck_et_dates"),
        CheckConstraint(_in("contract_type", CONTRACT_TYPES), name="ck_et_contract_type"),
        CheckConstraint(_in("working_time_system", WORKING_TIME_SYSTEMS), name="ck_et_wts"),
        CheckConstraint(_in("leave_policy", LEAVE_POLICIES), name="ck_et_leave_policy"),
        CheckConstraint("fte > 0 AND fte <= 1", name="ck_et_fte"),
        CheckConstraint("settlement_months IN (1, 2, 3, 4, 6, 12)", name="ck_et_settlement"),
        ExcludeConstraint(
            ("employee_id", "="),
            (text("daterange(valid_from, valid_to, '[]')"), "&&"),
            name="ex_et_no_overlap", using="gist",
        ),
    )
