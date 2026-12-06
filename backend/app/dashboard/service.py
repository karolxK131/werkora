"""Pulpit szefa i kadr (podstawowe raporty MVP). Liczone na bieżąco przy odczycie, bez nowych tabel.

Widzą: szef, administrator, księgowość (records.confirm). Kwoty kosztów – tylko szef (cost.view, D-06).
Założenia (docs/ZALOZENIA_EWIDENCJI.md, PU1–PU3):
- PU1: nadgodziny miesiąca: z ewidencji, gdy miesiąc jest zablokowany; w przeciwnym razie szacunek z zatwierdzonych kart.
- PU2: projekty „blisko budżetu” to te z wpisanymi godzinami ≥ 80% budżetu (wszystkie karty, także niezatwierdzone).
- PU3: koszty na pulpicie nie pobierają kursów z NBP – pokazują brak kursu, pobranie jest w raporcie kosztów.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.permissions import allowed
from ..costs import service as costs
from ..employees.models import Employee
from ..employees.service import today
from ..identity.models import User
from ..leave.models import LeaveRequest
from ..projects.models import OPEN_TASK_STATUSES, Project, Task
from ..projects.service import minutes_by_project
from ..worktime import periods
from ..worktime import records as R
from ..worktime.models import Timesheet, TimesheetDay

BUDGET_WARN_PCT = 80
TOP = 5


def _today(db: Session, cid: int) -> dict:
    d = today()
    employees = list(db.scalars(select(Employee).where(Employee.company_id == cid)))
    leave = (select(LeaveRequest, Employee).join(Employee, Employee.id == LeaveRequest.employee_id)
             .where(LeaveRequest.company_id == cid, LeaveRequest.status == "approved",
                    LeaveRequest.date_from <= d, LeaveRequest.date_to >= d)
             .order_by(Employee.last_name, Employee.first_name))
    absent = [{"employee_name": e.full_name, "leave_type": r.leave_type.name, "date_to": r.date_to}
              for r, e in db.execute(leave).all()]
    submitted = db.scalar(select(func.count()).select_from(Timesheet).where(
        Timesheet.company_id == cid, Timesheet.status == "submitted")) or 0
    overdue = db.scalar(select(func.count()).select_from(Task).join(Project, Project.id == Task.project_id).where(
        Task.company_id == cid, Task.status.in_(OPEN_TASK_STATUSES), Task.due_date < d,
        Project.archived_at.is_(None))) or 0
    projects = list(db.scalars(select(Project).where(
        Project.company_id == cid, Project.archived_at.is_(None), Project.budget_minutes > 0,
        Project.status.in_(("planned", "active", "on_hold")))))
    minutes = minutes_by_project(db, cid, [p.id for p in projects]) if projects else {}
    budget = sorted(({"id": p.id, "name": f"{p.number} · {p.name}" if p.number else p.name,
                      "total_minutes": minutes[p.id]["total"], "budget_minutes": p.budget_minutes,
                      "percent": round(100 * minutes[p.id]["total"] / p.budget_minutes)} for p in projects),
                    key=lambda x: -x["percent"])
    return {"employees_active": sum(e.status_on(d) == "active" for e in employees), "absent_today": absent,
            "timesheets_submitted": submitted, "tasks_overdue": overdue,
            "projects_budget": [b for b in budget if b["percent"] >= BUDGET_WARN_PCT]}


def _hours(db: Session, cid: int, m: date) -> dict:
    rows = db.execute(select(Timesheet.status, func.coalesce(func.sum(TimesheetDay.worked_minutes), 0))
                      .join(Timesheet, Timesheet.id == TimesheetDay.timesheet_id)
                      .where(TimesheetDay.company_id == cid, TimesheetDay.work_date.between(m, R.month_end(m)))
                      .group_by(Timesheet.status)).all()
    total = sum(int(v) for _, v in rows)
    approved = sum(int(v) for s, v in rows if s in ("approved", "locked"))
    return {"worked_minutes": total, "approved_minutes": approved}


def _overtime(db: Session, cid: int, m: date, locked: bool) -> dict:
    per: list[tuple[str, dict]] = []
    if locked:
        per = [(e.full_name, {"overtime_minutes": r.overtime_daily_minutes + r.overtime_weekly_minutes,
                              "overtime_50_minutes": r.overtime_50_minutes,
                              "overtime_100_minutes": r.overtime_100_minutes})
               for r, e in periods.current_records(db, cid, m)]
    else:
        terms = periods._terms_in(db, cid, m, R.month_end(m))
        uop = [i for i, ts in terms.items() if any(t.contract_type == "UOP" for t in ts)]
        for e in db.scalars(select(Employee).where(Employee.id.in_(uop or [-1]))):
            inp, _ = periods.build_input(db, e, m)
            per.append((e.full_name, R.build_month(inp).totals))
    keys = ("overtime_minutes", "overtime_50_minutes", "overtime_100_minutes")
    out = {k: sum(t.get(k, 0) for _, t in per) for k in keys}
    top = sorted(((n, t.get("overtime_minutes", 0)) for n, t in per), key=lambda x: -x[1])
    out["by_employee"] = [{"employee_name": n, "minutes": v} for n, v in top[:TOP] if v > 0]
    out["source"] = "records" if locked else "estimate"
    return out


def _costs(db: Session, cid: int, m: date) -> dict:
    frozen = costs.frozen_rows(db, cid, m)
    if frozen:
        rows, _ = costs._frozen_as_dicts(frozen)
        missing, status = [], "frozen"
    else:
        rows, _, missing = costs.compute(db, cid, m, fetch=False)
        status = "provisional"
    pln = [r["amount_pln"] for r in rows if r["amount_pln"] is not None]
    emp = [r["employer_cost_pln"] for r in rows if r.get("employer_cost_pln") is not None]
    return {"status": status, "estimated": costs.reference_date(m)[1] and not frozen,
            "amount_pln": f"{sum(pln, Decimal(0)):.2f}",
            "employer_cost_pln": f"{sum(emp, Decimal(0)):.2f}" if emp else None,
            "missing_rates": missing}


def dashboard(db: Session, user: User, m: date) -> dict:
    cid = user.company_id
    locked = periods.active_lock(db, cid, m) is not None
    month_open = not locked and m <= today()
    return {
        "month": periods.month_key(m), "locked": locked,
        "pending_timesheets": len(periods.blockers(db, cid, m)) if month_open else 0,
        "today": _today(db, cid), "hours": _hours(db, cid, m), "overtime": _overtime(db, cid, m, locked),
        "costs": _costs(db, cid, m) if allowed(user.role, "cost.view") else None,
    }


