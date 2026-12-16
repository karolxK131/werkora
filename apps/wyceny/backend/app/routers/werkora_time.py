"""Werkora (wspólna baza, faza 4): godziny z Czasu pracy przy zleceniu Wycen.

Czas pracy (schemat ``czas`` w tej samej bazie) udostępnia widoki ``werkora_job_hours`` i
``werkora_job_labor_cost``: godziny z kart pracy projektów powiązanych ze zleceniem oraz koszt pracy
z zamkniętych (zamrożonych) miesięcy. Widoki same zawężają wynik do firmy z ``app.tenant_id``; tu dodatkowo
filtrujemy po firmie zlecenia. Poza wspólną bazą (SQLite, osobny Czas pracy) odpowiedź ma ``available: false``.
"""

from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..auth import costs
from ..db import get_db
from ..models import Project, User
from ..util import get_or_404

router = APIRouter(prefix="/api", tags=["werkora"])

_VIEWS = ("czas.werkora_job_hours", "czas.werkora_job_labor_cost")


def available(db: Session) -> bool:
    if db.get_bind().dialect.name != "postgresql":
        return False
    checks = " AND ".join(f"to_regclass('{v}') IS NOT NULL AND has_table_privilege('{v}', 'SELECT')" for v in _VIEWS)
    return bool(db.execute(text(f"SELECT {checks}")).scalar())


def _hours(minutes: int) -> str:
    return str((Decimal(minutes) / 60).quantize(Decimal("0.01")))


@router.get("/projects/{pid}/time-hours")
def project_time_hours(pid: int, _: User = Depends(costs), db: Session = Depends(get_db)):
    """Godziny monterów z Czasu pracy przy tym zleceniu (zatwierdzone i wszystkie) i koszt pracy
    z zamkniętych miesięcy. Koszty – tylko role z uprawnieniem do kosztów."""
    p = get_or_404(db, Project, pid)
    out = {"available": False, "projects": [], "employees": [], "approved_hours": "0.00", "total_hours": "0.00",
           "frozen_cost_pln": "0.00", "frozen_employer_cost_pln": "0.00", "frozen_months": [], "estimated_hours": None}
    out["estimated_hours"] = str(p.total_hours) if p.total_hours is not None else None
    if not available(db):
        return out
    out["available"] = True
    args = {"pid": p.id, "t": str(p.tenant_id)}
    rows = db.execute(text(
        "SELECT czas_project_id, czas_project_name, employee_id, employee_name, approved_minutes, total_minutes, "
        "first_day, last_day FROM czas.werkora_job_hours WHERE estimate_project_id = :pid AND tenant_id = :t "
        "ORDER BY employee_name"), args).all()
    projects: dict[int, str] = {}
    approved = total = 0
    for r in rows:
        projects[r.czas_project_id] = r.czas_project_name
        approved += r.approved_minutes
        total += r.total_minutes
        out["employees"].append({"name": r.employee_name, "approved_hours": _hours(r.approved_minutes),
                                 "total_hours": _hours(r.total_minutes), "first_day": r.first_day,
                                 "last_day": r.last_day})
    out["projects"] = [{"id": k, "name": v} for k, v in projects.items()]
    out["approved_hours"], out["total_hours"] = _hours(approved), _hours(total)
    cost = db.execute(text(
        "SELECT period_month, amount_pln, employer_cost_pln FROM czas.werkora_job_labor_cost "
        "WHERE estimate_project_id = :pid AND tenant_id = :t ORDER BY period_month"), args).all()
    out["frozen_months"] = [c.period_month.isoformat()[:7] for c in cost]
    out["frozen_cost_pln"] = str(sum((c.amount_pln for c in cost), Decimal("0")).quantize(Decimal("0.01")))
    out["frozen_employer_cost_pln"] = str(
        sum((c.employer_cost_pln for c in cost), Decimal("0")).quantize(Decimal("0.01")))
    return out
