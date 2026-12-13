"""Projekty – minimum dla czasu projektowego (DATABASE_SCHEMA.md §7). Zadania – etap 6a, koszty – etap 7.

Czas rzeczywisty projektu jest wyliczany z `time_allocations` (podział dnia karty), nie przechowywany.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.columns import TS, CompanyMixin, TimestampMixin, now
from ..core.db import Base
from ..files.models import StoredFile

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
    # Werkora (wspólna baza, faza 3): zlecenie z Wycen (public.projects.id); bez klucza obcego między schematami
    estimate_project_id: Mapped[int | None] = mapped_column(BigInteger)

    members: Mapped[list[ProjectMember]] = relationship(back_populates="project", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("company_id", "number", name="uq_projects_number"),
        UniqueConstraint("company_id", "estimate_project_id", name="uq_projects_estimate"),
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


TASK_STATUSES = ("todo", "in_progress", "review", "done", "cancelled")
OPEN_TASK_STATUSES = ("todo", "in_progress", "review")
TASK_PRIORITIES = ("low", "normal", "high", "urgent")


class Task(CompanyMixin, TimestampMixin, Base):
    """Zadanie w projekcie (etap 6a). Historia zmian – w audit_log (entity='task')."""

    __tablename__ = "tasks"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    project_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    due_date: Mapped[date | None] = mapped_column(Date)
    priority: Mapped[str] = mapped_column(String(8), default="normal")
    status: Mapped[str] = mapped_column(String(12), default="todo")
    assignee_employee_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("employees.id", ondelete="SET NULL"), index=True)
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    completed_at: Mapped[datetime | None] = mapped_column(TS)
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0")   # kolejność w kolumnie Kanban

    __table_args__ = (
        Index("ix_tasks_board", "project_id", "status", "position"),
        CheckConstraint("status IN ('todo', 'in_progress', 'review', 'done', 'cancelled')", name="ck_tasks_status"),
        CheckConstraint("priority IN ('low', 'normal', 'high', 'urgent')", name="ck_tasks_priority"),
    )


class TaskComment(CompanyMixin, Base):
    __tablename__ = "task_comments"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    task_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    author_user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(TS, default=now)
    edited_at: Mapped[datetime | None] = mapped_column(TS)


class TaskAttachment(CompanyMixin, Base):
    """Załącznik zadania (po MVP, etap 6b). Plik w magazynie (stored_files)."""

    __tablename__ = "task_attachments"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    task_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    file_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("stored_files.id", ondelete="CASCADE"))
    uploaded_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(TS, default=now)

    file: Mapped[StoredFile] = relationship()
