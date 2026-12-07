"""Projekty – minimum dla czasu projektowego (DATABASE_SCHEMA.md §7). Zadania i koszty – etapy 6 i 7.

Czas rzeczywisty projektu jest wyliczany z `time_allocations` (podział dnia karty), nie przechowywany.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.columns import TS, CompanyMixin, TimestampMixin, now
from ..core.db import Base

PROJECT_STATUSES = ("planned", "active", "on_hold", "completed", "cancelled")
BOOKABLE_STATUSES = ("planned", "active")   # na te projekty można wpisywać czas


class Project(CompanyMixin, TimestampMixin, Base):
    __tablename__ = "projects"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    number: Mapped[str | None] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(200))
    client_name: Mapped[str | None] = mapped_column(String(200))
    location: Mapped[str | None] = mapped_column(String(200))
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(12), default="active")
    budget_minutes: Mapped[int | None] = mapped_column(Integer)
    manager_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    notes: Mapped[str | None] = mapped_column(Text)
    archived_at: Mapped[datetime | None] = mapped_column(TS)

    members: Mapped[list[ProjectMember]] = relationship(back_populates="project", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("company_id", "number", name="uq_projects_number"),
        CheckConstraint("status IN ('planned', 'active', 'on_hold', 'completed', 'cancelled')",
                        name="ck_projects_status"),
        CheckConstraint("budget_minutes IS NULL OR budget_minutes >= 0", name="ck_projects_budget"),
        CheckConstraint("end_date IS NULL OR start_date IS NULL OR end_date >= start_date", name="ck_projects_dates"),
    )


class ProjectMember(CompanyMixin, Base):
    __tablename__ = "project_members"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    project_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    added_at: Mapped[datetime] = mapped_column(TS, default=now)

    project: Mapped[Project] = relationship(back_populates="members")

    __table_args__ = (UniqueConstraint("project_id", "employee_id", name="uq_project_members"),)
