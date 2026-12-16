"""Przypomnienia w aplikacji (R-04, etap 4c). Liczone na bieżąco przy odczycie – bez workera i bez e-maili
(e-mail po decyzji o domenie, D-04). Każdy widzi tylko to, co dotyczy jego roli i zakresu.

- pracownik: karta za zakończony tydzień (ostatnie 4) niewysłana albo zwrócona do poprawy,
- przełożony: karty wysłane i czekające na zatwierdzenie dłużej niż 2 dni; wnioski urlopowe do decyzji,
- administrator / szef: poprzedni miesiąc niezablokowany,
- kadry: ewidencje wygenerowane i niepotwierdzone,
- wykonawca: swoje zadania po terminie (etap 6a),
- kadry i pracownik: dokumenty po terminie ważności albo kończące się w ciągu 30 dni (po MVP, DP3).
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.columns import now
from ..core.permissions import allowed
from ..employees.models import Employee
from ..employees.service import today
from ..identity.models import User
from . import periods
from .models import MonthlyTimeRecord, Timesheet

PENDING_DAYS = 2


def _week_label(w: date) -> str:
    e = w + timedelta(days=6)
    return f"{w:%d.%m}–{e:%d.%m}"


def _own(db: Session, user: User) -> list[dict]:
    from .service import WeekInfo

    e = db.get(Employee, user.employee_id) if user.employee_id else None
    if e is None or e.company_id != user.company_id:
        return []
    monday = today() - timedelta(days=today().weekday())
    weeks = [monday - timedelta(days=7 * k) for k in range(1, 5)]
    sheets = {ts.week_start: ts for ts in db.scalars(select(Timesheet).where(
        Timesheet.employee_id == e.id, Timesheet.week_start.in_(weeks)))}
    out = []
    for w in weeks:
        ts = sheets.get(w)
        if ts and ts.status in ("submitted", "approved", "locked"):
            continue
        if ts and ts.status == "rejected":
            out.append({"kind": "timesheet_rejected", "level": "error", "link": f"/karta/{w.isoformat()}",
                        "message": f"Popraw kartę za tydzień {_week_label(w)} – przełożony zwrócił ją do poprawy"})
            continue
        info = WeekInfo(db, e, w)
        if periods.week_fully_locked(db, e.company_id, w):
            continue
        if ts is not None or any(info.scheduled(d) for d in info.days):
            out.append({"kind": "timesheet_missing", "level": "warning", "link": f"/karta/{w.isoformat()}",
                        "message": f"Wyślij kartę za tydzień {_week_label(w)}"})
    return out


def _approver(db: Session, user: User) -> list[dict]:
    from ..leave import service as leave_service
    from . import service

    out = []
    limit = now() - timedelta(days=PENDING_DAYS)
    old = [ts for ts in db.scalars(select(Timesheet).where(
        Timesheet.company_id == user.company_id, Timesheet.status == "submitted", Timesheet.submitted_at < limit))
        if service.can_approve(db, user, ts)]
    if old:
        out.append({"kind": "approvals_pending", "level": "warning", "link": "/zatwierdzanie",
                    "message": f"Karty czekające na zatwierdzenie dłużej niż {PENDING_DAYS} dni: {len(old)}"})
    if allowed(user.role, "leave.approve"):
        pending = [r for r in leave_service.list_requests(db, user, "submitted", None, None)
                   if leave_service.can_decide(db, user, r)]
        if pending:
            out.append({"kind": "leave_pending", "level": "info", "link": "/urlopy-kadry",
                        "message": f"Wnioski urlopowe do decyzji: {len(pending)}"})
    return out


def _period(db: Session, user: User) -> list[dict]:
    prev = (today().replace(day=1) - timedelta(days=1)).replace(day=1)
    if periods.active_lock(db, user.company_id, prev):
        return []
    n = len(periods.blockers(db, user.company_id, prev))
    label = f"{prev:%m.%Y}"
    msg = (f"Miesiąc {label} gotowy do zablokowania" if n == 0
           else f"Miesiąc {label} niezablokowany – karty do uzupełnienia lub zatwierdzenia: {n}")
    return [{"kind": "period_unlocked", "level": "info", "link": f"/miesiac/{periods.month_key(prev)}",
             "message": msg}]


def _records(db: Session, user: User) -> list[dict]:
    rows = db.execute(select(MonthlyTimeRecord.period_month, func.count()).where(
        MonthlyTimeRecord.company_id == user.company_id, MonthlyTimeRecord.status == "generated")
        .group_by(MonthlyTimeRecord.period_month).order_by(MonthlyTimeRecord.period_month)).all()
    return [{"kind": "records_unconfirmed", "level": "info", "link": f"/miesiac/{periods.month_key(m)}",
             "message": f"Ewidencje za {m:%m.%Y} do potwierdzenia: {n}"} for m, n in rows]


def _tasks(db: Session, user: User) -> list[dict]:
    from ..projects.tasks import overdue_count

    n = overdue_count(db, user)
    return [{"kind": "tasks_overdue", "level": "warning", "link": "/moje-zadania",
             "message": f"Zadania po terminie: {n}"}] if n else []


def _documents(db: Session, user: User) -> list[dict]:
    from ..documents.service import expiring

    out = []
    if user.employee_id:
        for d in expiring(db, user, employee_id=user.employee_id):
            when = "po terminie" if d["validity"] == "expired" else "kończy się"
            out.append({"kind": "document_own", "level": "error" if d["validity"] == "expired" else "warning",
                        "link": None, "message": f"{d['title']}: ważność {when} ({d['valid_until']:%d.%m.%Y})"})
    if allowed(user.role, "documents.deadlines"):
        rows = expiring(db, user)
        expired = sum(1 for d in rows if d["validity"] == "expired")
        if rows:
            what = "Dokumenty pracowników" if allowed(user.role, "documents.manage") else "Badania i BHP zespołu"
            msg = f"{what}: po terminie {expired}, kończące się w 30 dni {len(rows) - expired}"
            out.append({"kind": "documents_expiring", "level": "error" if expired else "warning",
                        "link": "/dokumenty", "message": msg})
    return out


def _inactive_accounts(db: Session, user: User) -> list[dict]:
    """Konto wyłączone (np. odebrany dostęp), a pracownik nadal w kartotece jako aktywny (R2 14) – szef kończy
    współpracę świadomie, program tylko o tym przypomina."""
    day = today()
    rows = db.scalars(select(Employee).join(User, User.employee_id == Employee.id).where(
        Employee.company_id == user.company_id, Employee.archived_at.is_(None), User.active.is_(False),
        Employee.cooperation_start <= day,
        (Employee.cooperation_end.is_(None)) | (Employee.cooperation_end >= day))).all()
    if not rows:
        return []
    names = ", ".join(e.full_name for e in rows[:3]) + ("…" if len(rows) > 3 else "")
    return [{"kind": "inactive_accounts", "level": "warning", "link": f"/pracownicy/{rows[0].id}",
             "message": f"Konto nieaktywne, a współpraca trwa: {names}. Zakończ współpracę, jeśli osoba odeszła."}]


def reminders(db: Session, user: User) -> list[dict]:
    out = _own(db, user) + _tasks(db, user) + _documents(db, user)
    if allowed(user.role, "timesheet.approve"):
        out += _approver(db, user)
    if allowed(user.role, "employee.manage"):
        out += _inactive_accounts(db, user)
    if allowed(user.role, "period.lock"):
        out += _period(db, user)
    if allowed(user.role, "records.confirm"):
        out += _records(db, user)
    return out
