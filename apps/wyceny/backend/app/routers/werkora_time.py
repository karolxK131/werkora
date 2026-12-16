"""Werkora (wspólna baza, faza 4): godziny z Czasu pracy przy zleceniu Wycen.

Czas pracy (schemat ``czas`` w tej samej bazie) udostępnia widoki ``werkora_job_hours`` i
``werkora_job_labor_cost``: godziny z kart pracy projektów powiązanych ze zleceniem oraz koszt pracy
z zamkniętych (zamrożonych) miesięcy. Widoki same zawężają wynik do firmy z ``app.tenant_id``; tu dodatkowo
filtrujemy po firmie zlecenia. Poza wspólną bazą (SQLite, osobny Czas pracy) odpowiedź ma ``available: false``.
"""

from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import bindparam, text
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


# Komunikat, gdy zlecenie nie ma zatwierdzonych kart (albo Czas pracy jest niedostępny) – D-W7
NO_APPROVED_CARDS = "Brak zatwierdzonych kart czasu pracy dla tego zlecenia"
COST_AFTER_CLOSE = "Koszt pracy pojawi się po zamknięciu miesiąca w Czasie pracy"


def job_labor(db: Session, tenant_id, pids: list[int]) -> dict[int, dict]:
    """Godziny i koszt pracy zleceń z KART Czasu pracy (D-W7) – jedno źródło dla Realizacji, kosztu zlecenia
    i protokołu. Godziny „zatwierdzone” to karty zatwierdzone/zablokowane; „oczekujące” – wysłane, jeszcze
    niezatwierdzone (osobna informacja, nie wchodzą do kosztu). Koszt = stawki pracowników z Czasu pracy,
    tylko z zamkniętych miesięcy (bieżący liczy silnik Czasu pracy – D-W5), w PLN."""
    out: dict[int, dict] = {}
    for pid in pids:
        out[pid] = {"available": False, "approved_hours": "0.00", "pending_hours": "0.00", "labor_cost": "0.00",
                    "employer_cost": "0.00", "cost_months": [], "cost_pending": False, "employees": [],
                    "projects": [], "message": NO_APPROVED_CARDS}
    if not pids or not available(db):
        return out
    args = {"ids": list(pids), "t": str(tenant_id)}
    rows = db.execute(text(
        "SELECT estimate_project_id, czas_project_id, czas_project_name, employee_name, approved_minutes, "
        "total_minutes FROM czas.werkora_job_hours WHERE estimate_project_id IN :ids AND tenant_id = :t "
        "ORDER BY employee_name").bindparams(bindparam("ids", expanding=True)), args).all()
    minutes: dict[int, list[int]] = {pid: [0, 0] for pid in pids}
    for r in rows:
        o = out[r.estimate_project_id]
        o["available"] = True
        minutes[r.estimate_project_id][0] += r.approved_minutes
        minutes[r.estimate_project_id][1] += r.total_minutes
        o["employees"].append({"name": r.employee_name, "approved_hours": _hours(r.approved_minutes),
                               "pending_hours": _hours(r.total_minutes - r.approved_minutes)})
        if not any(x["id"] == r.czas_project_id for x in o["projects"]):
            o["projects"].append({"id": r.czas_project_id, "name": r.czas_project_name})
    cost = db.execute(text(
        "SELECT estimate_project_id, period_month, amount_pln, employer_cost_pln FROM czas.werkora_job_labor_cost "
        "WHERE estimate_project_id IN :ids AND tenant_id = :t ORDER BY period_month"
    ).bindparams(bindparam("ids", expanding=True)), args).all()
    for pid in pids:
        o = out[pid]
        approved, total = minutes[pid]
        o["available"] = True
        o["approved_hours"], o["pending_hours"] = _hours(approved), _hours(total - approved)
        cs = [c for c in cost if c.estimate_project_id == pid]
        o["cost_months"] = [c.period_month.isoformat()[:7] for c in cs]
        o["labor_cost"] = str(sum((c.amount_pln for c in cs), Decimal("0")).quantize(Decimal("0.01")))
        o["employer_cost"] = str(sum((c.employer_cost_pln for c in cs), Decimal("0")).quantize(Decimal("0.01")))
        if approved == 0:
            o["message"] = NO_APPROVED_CARDS
        else:
            o["message"] = None
            o["cost_pending"] = not cs  # są zatwierdzone godziny, ale żaden miesiąc nie jest jeszcze zamknięty
            if o["cost_pending"]:
                o["cost_note"] = COST_AFTER_CLOSE
    return out


@router.get("/projects/{pid}/time-hours")
def project_time_hours(pid: int, _: User = Depends(costs), db: Session = Depends(get_db)):
    """Godziny monterów z Czasu pracy przy tym zleceniu (zatwierdzone i wszystkie) i koszt pracy
    z zamkniętych miesięcy. Koszty – tylko role z uprawnieniem do kosztów."""
    p = get_or_404(db, Project, pid)
    out = {"available": False, "projects": [], "employees": [], "approved_hours": "0.00", "total_hours": "0.00",
           "frozen_cost_pln": "0.00", "frozen_employer_cost_pln": "0.00", "frozen_months": [], "estimated_hours": None}
    out["estimated_hours"] = str(p.total_hours) if p.total_hours is not None else None
    out["pending_hours"] = "0.00"
    out["message"] = NO_APPROVED_CARDS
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
    out["pending_hours"] = _hours(total - approved)
    out["message"] = None if approved else NO_APPROVED_CARDS
    cost = db.execute(text(
        "SELECT period_month, amount_pln, employer_cost_pln FROM czas.werkora_job_labor_cost "
        "WHERE estimate_project_id = :pid AND tenant_id = :t ORDER BY period_month"), args).all()
    out["frozen_months"] = [c.period_month.isoformat()[:7] for c in cost]
    out["frozen_cost_pln"] = str(sum((c.amount_pln for c in cost), Decimal("0")).quantize(Decimal("0.01")))
    out["frozen_employer_cost_pln"] = str(
        sum((c.employer_cost_pln for c in cost), Decimal("0")).quantize(Decimal("0.01")))
    return out
