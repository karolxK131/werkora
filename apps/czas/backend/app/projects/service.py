"""Projekty: lista w zakresie, członkowie, godziny z kart (TIME_TRACKING_DESIGN.md §5)."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..core.audit import audit
from ..core.permissions import ADMIN, MANAGER, OWNER, allowed
from ..employees.models import Employee
from ..identity.models import User
from ..worktime.models import TimeAllocation, Timesheet, TimesheetDay
from . import estimates
from .models import BOOKABLE_STATUSES, Project, ProjectMember

ALL_PROJECTS_ROLES = (OWNER, ADMIN, "ACCOUNTANT")


def can_manage(user: User, p: Project | None = None) -> bool:
    """Szef i administrator – wszystkie projekty; kierownik – projekty, którymi kieruje (i nowe)."""
    if not allowed(user.role, "project.manage"):
        return False
    if user.role in (OWNER, ADMIN) or p is None:
        return True
    return user.role == MANAGER and p.manager_user_id == user.id


def _visible_stmt(user: User):
    stmt = select(Project).where(Project.company_id == user.company_id, Project.archived_at.is_(None))
    if user.role in ALL_PROJECTS_ROLES:
        return stmt
    member = select(ProjectMember.project_id).where(ProjectMember.employee_id == (user.employee_id or -1))
    conds = [Project.id.in_(member)]
    if user.role == MANAGER:
        conds.append(Project.manager_user_id == user.id)
    return stmt.where(or_(*conds))


def list_projects(db: Session, user: User, status: str | None = None) -> list[Project]:
    stmt = _visible_stmt(user)
    if status:
        stmt = stmt.where(Project.status == status)
    return list(db.scalars(stmt.order_by(Project.status != "active", Project.name)))


def get_project(db: Session, user: User, project_id: int) -> Project:
    p = db.scalar(_visible_stmt(user).where(Project.id == project_id))
    if p is None:
        raise HTTPException(404, "Nie znaleziono projektu")
    return p


def bookable_for(db: Session, employee_id: int, company_id: int) -> list[Project]:
    """Projekty, na które pracownik może wpisywać czas: jest członkiem, projekt planowany lub aktywny."""
    return list(db.scalars(select(Project).join(ProjectMember).where(
        Project.company_id == company_id, ProjectMember.employee_id == employee_id,
        Project.status.in_(BOOKABLE_STATUSES), Project.archived_at.is_(None)).order_by(Project.name)))


def minutes_by_project(db: Session, company_id: int, project_ids: list[int]) -> dict[int, dict[str, int]]:
    """Minuty z kart: zatwierdzone i wszystkie (wersje robocze, wysłane, zatwierdzone)."""
    rows = db.execute(select(TimeAllocation.project_id, Timesheet.status, func.sum(TimeAllocation.minutes))
                      .join(TimesheetDay, TimesheetDay.id == TimeAllocation.timesheet_day_id)
                      .join(Timesheet, Timesheet.id == TimesheetDay.timesheet_id)
                      .where(TimeAllocation.company_id == company_id, TimeAllocation.project_id.in_(project_ids))
                      .group_by(TimeAllocation.project_id, Timesheet.status)).all()
    out: dict[int, dict[str, int]] = {pid: {"approved": 0, "total": 0} for pid in project_ids}
    for pid, status, minutes in rows:
        out[pid]["total"] += int(minutes)
        if status == "approved":
            out[pid]["approved"] += int(minutes)
    return out


def project_out(db: Session, user: User, p: Project, minutes: dict[str, int] | None = None,
                jobs: dict[int, dict] | None = None) -> dict:
    m = minutes or minutes_by_project(db, user.company_id, [p.id])[p.id]
    if jobs is None:
        jobs = estimates.jobs_by_id(db, user.company_id, [p.estimate_project_id])
    manager = db.get(User, p.manager_user_id) if p.manager_user_id else None
    pct = round(100 * m["total"] / p.budget_minutes) if p.budget_minutes else None
    job = jobs.get(p.estimate_project_id)
    # klient żyje w Wycenach – przy powiązanym zleceniu czytamy go stamtąd, a nie ze starej kopii (R2 20)
    client = job["client_name"] if job and job.get("client_name") else p.client_name
    return {"id": p.id, "number": p.number, "name": p.name, "client_name": client, "location": p.location,
            "start_date": p.start_date, "end_date": p.end_date, "status": p.status,
            "budget_minutes": p.budget_minutes, "manager_user_id": p.manager_user_id,
            "manager_name": manager.name if manager else None, "notes": p.notes,
            "approved_minutes": m["approved"], "total_minutes": m["total"], "budget_percent": pct,
            "members_count": len(p.members), "can_manage": can_manage(user, p),
            "estimate_project_id": p.estimate_project_id, "estimate": job,
            # zlecenie powiązane, ale zniknęło z Wycen (kosz / usunięte) – interfejs pokazuje ostrzeżenie (R2 19)
            "estimate_missing": bool(p.estimate_project_id and job is None and estimates.enabled(db))}


def detail(db: Session, user: User, p: Project) -> dict:
    out = project_out(db, user, p)
    rows = db.execute(select(Employee.id, Employee.first_name, Employee.last_name,
                             func.coalesce(func.sum(TimeAllocation.minutes), 0))
                      .select_from(ProjectMember).join(Employee, Employee.id == ProjectMember.employee_id)
                      .outerjoin(TimesheetDay, TimesheetDay.employee_id == Employee.id)
                      .outerjoin(TimeAllocation, (TimeAllocation.timesheet_day_id == TimesheetDay.id)
                                 & (TimeAllocation.project_id == p.id))
                      .where(ProjectMember.project_id == p.id)
                      .group_by(Employee.id).order_by(Employee.last_name, Employee.first_name)).all()
    # godziny innych osób widzi tylko ten, kto zarządza projektem lub ma wgląd w całą firmę (D5, prywatność)
    see_all = user.role in ALL_PROJECTS_ROLES or can_manage(user, p)
    out["members"] = [{"employee_id": i, "name": f"{f} {last}",
                       "minutes": int(m) if see_all or i == user.employee_id else None}
                      for i, f, last, m in rows]
    return out


def save(db: Session, user: User, p: Project | None, data: dict) -> Project:
    if not can_manage(user, p):
        raise HTTPException(403, "Brak uprawnień do projektu")
    if user.role == MANAGER and data.get("manager_user_id") not in (None, user.id):
        raise HTTPException(403, "Kierownik może prowadzić tylko własne projekty")
    job_id = data.get("estimate_project_id")
    if job_id is not None and (p is None or p.estimate_project_id != job_id):
        estimates.apply_job(db, user.company_id, data)
        if db.scalar(select(Project.id).where(Project.company_id == user.company_id,
                                              Project.estimate_project_id == job_id)):
            raise HTTPException(409, "To zlecenie ma już projekt w Czasie pracy")
    if p is None:
        if user.role == MANAGER:
            data["manager_user_id"] = user.id
        p = Project(company_id=user.company_id, **data)
        db.add(p)
        db.flush()
        audit(db, user, "create", "project", p.id, name=p.name)
    else:
        changes = {k: [str(getattr(p, k)), str(v)] for k, v in data.items() if getattr(p, k) != v}
        for k, v in data.items():
            setattr(p, k, v)
        if changes:
            audit(db, user, "update", "project", p.id, **changes)
    return p


def add_member(db: Session, user: User, p: Project, employee_id: int) -> None:
    if not can_manage(user, p):
        raise HTTPException(403, "Brak uprawnień do projektu")
    e = db.get(Employee, employee_id)
    if e is None or e.company_id != user.company_id:
        raise HTTPException(404, "Nie znaleziono pracownika")
    if db.scalar(select(ProjectMember.id).where(ProjectMember.project_id == p.id,
                                                ProjectMember.employee_id == employee_id)):
        raise HTTPException(409, "Pracownik jest już w projekcie")
    db.add(ProjectMember(company_id=p.company_id, project_id=p.id, employee_id=employee_id))
    audit(db, user, "add_member", "project", p.id, employee_id=employee_id)


def remove_member(db: Session, user: User, p: Project, employee_id: int) -> None:
    """Usunięcie z projektu nie kasuje wpisanych godzin – blokuje tylko nowe wpisy."""
    if not can_manage(user, p):
        raise HTTPException(403, "Brak uprawnień do projektu")
    m = db.scalar(select(ProjectMember).where(ProjectMember.project_id == p.id,
                                              ProjectMember.employee_id == employee_id))
    if m is None:
        raise HTTPException(404, "Pracownik nie jest w projekcie")
    db.delete(m)
    audit(db, user, "remove_member", "project", p.id, employee_id=employee_id)
