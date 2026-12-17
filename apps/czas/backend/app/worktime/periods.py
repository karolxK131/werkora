"""Blokada miesiąca i miesięczna ewidencja (TIME_TRACKING_DESIGN.md §3–4, etap 4c).

Blokada: wszystkie karty tygodni dotykających miesiąca muszą być zatwierdzone, a pracownik na umowie
o pracę musi mieć kartę za każdy tydzień z dniami roboczymi. Skutki blokady:
- dni zablokowanego miesiąca są tylko do odczytu (karty, wnioski urlopowe) – zmiana = 423,
- karta, której wszystkie dni należą do zablokowanych miesięcy, dostaje status `locked`,
- dla każdego pracownika powstaje migawka ewidencji (`monthly_time_records`, status `generated`),
  którą potwierdzają kadry (`records.confirm`).
Odblokowanie wymaga powodu; ewidencje miesiąca stają się nieaktualne (`superseded`), a ponowna blokada
generuje kolejną rewizję.
"""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..core.audit import audit
from ..core.columns import now
from ..employees.models import Employee, EmploymentTerms
from ..employees.service import today
from ..identity.models import User
from ..leave.models import LeaveRequest as LR
from ..leave.models import LeaveRequestDay, LeaveType
from ..org.models import CompanySettings, PublicHoliday, WorkSchedule
from . import records as R
from .models import MonthlyTimeRecord, PeriodLock, Timesheet, TimesheetDay

# ---------------- miesiące ----------------


def parse_month(value: str) -> date:
    try:
        y, m = value.split("-")
        return date(int(y), int(m), 1)
    except ValueError:
        raise HTTPException(422, "Miesiąc w formacie RRRR-MM") from None


def month_key(m: date) -> str:
    return f"{m.year:04d}-{m.month:02d}"


def _first(d: date) -> date:
    return d.replace(day=1)


def active_lock(db: Session, company_id: int, m: date) -> PeriodLock | None:
    return db.scalar(select(PeriodLock).where(PeriodLock.company_id == company_id, PeriodLock.period_month == m,
                                              PeriodLock.unlocked_at.is_(None)))


def locked_dates(db: Session, company_id: int, dates) -> set[date]:
    dates = set(dates)
    if not dates:
        return set()
    months = {_first(d) for d in dates}
    locked = set(db.scalars(select(PeriodLock.period_month).where(
        PeriodLock.company_id == company_id, PeriodLock.period_month.in_(months), PeriodLock.unlocked_at.is_(None))))
    return {d for d in dates if _first(d) in locked}


def check_open(db: Session, company_id: int, dates, what: str = "Zmiana") -> None:
    """423, gdy którykolwiek dzień należy do zablokowanego miesiąca."""
    hit = locked_dates(db, company_id, dates)
    if hit:
        months = [f"{m:02d}.{y}" for y, m in sorted({(d.year, d.month) for d in hit})]
        raise HTTPException(423, f"{what} – miesiąc jest zablokowany ({', '.join(months)}), więc nie można tego "
                                 "zrobić. Odblokować może administrator lub szef, podając powód.")


def check_open_from(db: Session, company_id: int, start: date, what: str = "Zmiana") -> None:
    """423, gdy zmiana obowiązująca od `start` dotyka zablokowanego miesiąca (stawki, warunki zatrudnienia)."""
    months = sorted(db.scalars(select(PeriodLock.period_month).where(
        PeriodLock.company_id == company_id, PeriodLock.unlocked_at.is_(None))))
    hit = [m for m in months if R.month_end(m) >= start]
    if hit:
        raise HTTPException(423, f"{what} – obowiązywałaby w zablokowanym miesiącu "
                                 f"({', '.join(f'{m.month:02d}.{m.year}' for m in hit)}). "
                                 "Odblokować miesiąc może administrator lub szef, podając powód.")


def week_fully_locked(db: Session, company_id: int, week_start: date) -> bool:
    days = [week_start + timedelta(days=i) for i in range(7)]
    return len(locked_dates(db, company_id, days)) == 7


# ---------------- stan miesiąca ----------------


def _weeks(m: date) -> list[date]:
    first = m - timedelta(days=m.weekday())
    end = R.month_end(m)
    out = []
    while first <= end:
        out.append(first)
        first += timedelta(days=7)
    return out


def _terms_in(db: Session, company_id: int, start: date, end: date) -> dict[int, list[EmploymentTerms]]:
    out: dict[int, list[EmploymentTerms]] = {}
    for t in db.scalars(select(EmploymentTerms).where(
            EmploymentTerms.company_id == company_id, EmploymentTerms.valid_from <= end,
            or_(EmploymentTerms.valid_to.is_(None), EmploymentTerms.valid_to >= start))
            .order_by(EmploymentTerms.valid_from)):
        out.setdefault(t.employee_id, []).append(t)
    return out


def blockers(db: Session, company_id: int, m: date) -> list[dict]:
    """Karty niezatwierdzone i brakujące (UOP) w tygodniach dotykających miesiąca."""
    from .service import WeekInfo  # import tu, bo service importuje ten moduł

    weeks = _weeks(m)
    end = R.month_end(m)
    terms = _terms_in(db, company_id, m, end)
    if not terms:
        return []
    employees = {e.id: e for e in db.scalars(select(Employee).where(Employee.id.in_(terms)))}
    sheets = {(ts.employee_id, ts.week_start): ts for ts in db.scalars(select(Timesheet).where(
        Timesheet.company_id == company_id, Timesheet.week_start.in_(weeks), Timesheet.employee_id.in_(terms)))}
    out = []
    for emp_id in sorted(terms, key=lambda i: (employees[i].last_name, employees[i].first_name)):
        e = employees[emp_id]
        uop = any(t.contract_type == "UOP" for t in terms[emp_id])
        for w in weeks:
            ts = sheets.get((emp_id, w))
            if ts is not None:
                if ts.status not in ("approved", "locked"):
                    out.append({"employee_id": emp_id, "employee_name": e.full_name, "week_start": w,
                                "status": ts.status, "timesheet_id": ts.id})
                continue
            if not uop:
                continue
            info = WeekInfo(db, e, w)
            if any(info.scheduled(d) and m <= d <= end for d in info.days):
                out.append({"employee_id": emp_id, "employee_name": e.full_name, "week_start": w,
                            "status": None, "timesheet_id": None})
    return out


def _names(db: Session, ids) -> dict[int, str]:
    ids = [i for i in ids if i]
    return dict(db.execute(select(User.id, User.name).where(User.id.in_(ids))).all()) if ids else {}


def record_item(r: MonthlyTimeRecord, e: Employee) -> dict:
    return {"id": r.id, "employee_id": e.id, "employee_name": e.full_name, "period_month": r.period_month,
            "revision": r.revision, "status": r.status, "contract_type": r.contract_type,
            "norm_minutes": r.norm_minutes, "worked_minutes": r.worked_minutes, "night_minutes": r.night_minutes,
            "sunday_minutes": r.sunday_minutes, "holiday_minutes": r.holiday_minutes,
            "overtime_50_minutes": r.overtime_50_minutes, "overtime_100_minutes": r.overtime_100_minutes,
            "overtime_minutes": r.overtime_daily_minutes + r.overtime_weekly_minutes,
            "absence_minutes": r.absence_minutes, "warnings_count": len(r.warnings or []),
            "confirmed_at": r.confirmed_at}


def current_records(db: Session, company_id: int, m: date) -> list[tuple[MonthlyTimeRecord, Employee]]:
    stmt = select(MonthlyTimeRecord, Employee).join(Employee, Employee.id == MonthlyTimeRecord.employee_id)
    return list(db.execute(stmt.where(MonthlyTimeRecord.company_id == company_id, MonthlyTimeRecord.period_month == m,
                                  MonthlyTimeRecord.status != "superseded")
                           .order_by(Employee.last_name, Employee.first_name)).all())


def status(db: Session, user: User, m: date) -> dict:
    cid = user.company_id
    lock = active_lock(db, cid, m)
    history = list(db.scalars(select(PeriodLock).where(PeriodLock.company_id == cid, PeriodLock.period_month == m)
                              .order_by(PeriodLock.locked_at.desc())))
    names = _names(db, {x.locked_by for x in history} | {x.unlocked_by for x in history})
    counts = dict(db.execute(select(Timesheet.status, func.count()).where(
        Timesheet.company_id == cid, Timesheet.week_start.in_(_weeks(m))).group_by(Timesheet.status)).all())
    blocking = [] if lock else blockers(db, cid, m)
    counts["missing"] = sum(1 for b in blocking if b["status"] is None)
    past = R.month_end(m) < today()
    from ..costs import service as costs

    missing_rates = [] if lock or not past else costs.missing_rates(db, cid, m)
    return {
        "month": month_key(m), "locked": lock is not None, "past": past,
        "can_lock": lock is None and past and not blocking and not missing_rates,
        "missing_rates": missing_rates,
        "lock": {"locked_at": lock.locked_at, "locked_by": names.get(lock.locked_by)} if lock else None,
        "history": [{"locked_at": x.locked_at, "locked_by": names.get(x.locked_by), "unlocked_at": x.unlocked_at,
                     "unlocked_by": names.get(x.unlocked_by), "unlock_reason": x.unlock_reason} for x in history],
        "counts": counts, "blockers": blocking,
        "records": [record_item(r, e) for r, e in current_records(db, cid, m)],
    }


# ---------------- blokada ----------------


def lock(db: Session, user: User, m: date) -> dict:
    cid = user.company_id
    if active_lock(db, cid, m):
        raise HTTPException(409, "Miesiąc jest już zablokowany")
    if R.month_end(m) >= today():
        raise HTTPException(422, "Zablokować można tylko miesiąc, który się skończył")
    blocking = blockers(db, cid, m)
    if blocking:
        raise HTTPException(409, f"Nie wszystkie karty miesiąca są zatwierdzone ({len(blocking)}) – lista na "
                                 "stronie miesiąca")
    db.add(PeriodLock(company_id=cid, period_month=m, locked_by=user.id))
    db.flush()
    from .service import _revise  # karta → locked z rewizją

    for ts in db.scalars(select(Timesheet).where(Timesheet.company_id == cid, Timesheet.week_start.in_(_weeks(m)),
                                                 Timesheet.status == "approved")):
        if week_fully_locked(db, cid, ts.week_start):
            ts.status = "locked"
            ts.version += 1
            _revise(db, ts, user, "lock", "approved", f"blokada miesiąca {month_key(m)}")
    from ..costs import service as costs  # koszty: zamrożenie z kursem (C-05); brak kursu = 409 (C-07)

    frozen = costs.freeze(db, user, m)
    generated = 0
    terms = _terms_in(db, cid, m, R.month_end(m))
    for emp_id in terms:
        generate(db, user, db.get(Employee, emp_id), m)
        generated += 1
    audit(db, user, "lock", "period", None, month=month_key(m), records=generated, cost_rows=frozen)
    return {"locked": True, "records": generated}


def unlock(db: Session, user: User, m: date, reason: str) -> dict:
    cid = user.company_id
    lk = active_lock(db, cid, m)
    if lk is None:
        raise HTTPException(409, "Miesiąc nie jest zablokowany")
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise HTTPException(422, "Odblokowanie wymaga powodu")
    lk.unlocked_at, lk.unlocked_by, lk.unlock_reason = now(), user.id, reason
    db.flush()
    from .service import _revise

    for ts in db.scalars(select(Timesheet).where(Timesheet.company_id == cid, Timesheet.week_start.in_(_weeks(m)),
                                                 Timesheet.status == "locked")):
        if not week_fully_locked(db, cid, ts.week_start):
            ts.status = "approved"
            ts.version += 1
            _revise(db, ts, user, "unlock", "locked", reason)
    from ..costs import service as costs

    costs.unfreeze(db, user, m, reason)
    superseded = 0
    for r, _ in current_records(db, cid, m):
        r.status = "superseded"
        superseded += 1
    audit(db, user, "unlock", "period", lk.id, month=month_key(m), reason=reason, superseded=superseded)
    return {"locked": False, "superseded": superseded}


# ---------------- ewidencja ----------------


def _schedules(db: Session, company_id: int, terms: list[EmploymentTerms]) -> dict[int | None, WorkSchedule | None]:
    out: dict[int | None, WorkSchedule | None] = {}
    fallback = db.scalar(select(WorkSchedule).where(WorkSchedule.company_id == company_id,
                                                    WorkSchedule.archived_at.is_(None)).order_by(WorkSchedule.id).limit(1))
    for t in terms:
        if t.schedule_id:
            out[t.schedule_id] = db.get(WorkSchedule, t.schedule_id)
    out[None] = fallback
    return out


def build_input(db: Session, employee: Employee, m: date) -> tuple[R.MonthInput, EmploymentTerms | None]:
    cid = employee.company_id
    end = R.month_end(m)
    month_terms = _terms_in(db, cid, m, end).get(employee.id, [])
    last = month_terms[-1] if month_terms else None
    settlement = last.settlement_months if last and last.contract_type == "UOP" else 1
    start = R.period_start(m, settlement)
    all_terms = _terms_in(db, cid, start, end).get(employee.id, [])
    scheds = _schedules(db, cid, all_terms)
    holidays = dict(db.execute(select(PublicHoliday.date, PublicHoliday.name).where(
        PublicHoliday.country == "PL", PublicHoliday.date.between(start, end))).all())

    def terms_for(d: date) -> EmploymentTerms | None:
        if d < employee.cooperation_start or (employee.cooperation_end and d > employee.cooperation_end):
            return None
        return next((t for t in all_terms if t.valid_from <= d and (t.valid_to is None or t.valid_to >= d)), None)

    employed: dict[date, float] = {}
    scheduled: set[date] = set()
    d = start
    while d <= end:
        t = terms_for(d)
        if t:
            if t.contract_type == "UOP":
                employed[d] = float(t.fte)
            s = scheds.get(t.schedule_id) if t.schedule_id else (scheds[None] if t.contract_type == "UOP" else None)
            sd = next((x for x in s.days if x.day_index == d.weekday()), None) if s else None
            if sd and sd.is_working and d not in holidays:
                scheduled.add(d)
        d += timedelta(days=1)
    sched = (scheds.get(last.schedule_id) if last and last.schedule_id else scheds[None]) if last else None
    daily_norm = sched.daily_norm_min if sched else 480

    rows = db.execute(select(TimesheetDay, Timesheet.status).join(Timesheet, Timesheet.id == TimesheetDay.timesheet_id)
                      .where(TimesheetDay.company_id == cid, TimesheetDay.employee_id == employee.id,
                             TimesheetDay.work_date.between(start - timedelta(days=1), end))).all()
    leave_ids = {x.leave_request_id for x, _ in rows if x.leave_request_id}
    leave_info: dict[tuple[int, date], tuple[str, int]] = {}
    if leave_ids:
        for lrd, name in db.execute(select(LeaveRequestDay, LeaveType.name)
                                    .join(LR, LR.id == LeaveRequestDay.leave_request_id)
                                    .join(LeaveType, LeaveType.id == LR.leave_type_id)
                                    .where(LeaveRequestDay.leave_request_id.in_(leave_ids))):
            leave_info[(lrd.leave_request_id, lrd.work_date)] = (name, lrd.minutes)
    days: list[R.DayRec] = []
    prev = None
    for x, st in rows:
        if st not in ("approved", "locked"):
            continue
        t = terms_for(x.work_date)
        label, minutes = leave_info.get((x.leave_request_id, x.work_date), (None, None))
        if minutes is None and x.day_type in R.ABSENCES:
            minutes = round(daily_norm * float(t.fte if t else 1))
        rec = R.DayRec(x.work_date, x.day_type, x.start_time, x.end_time, x.break_minutes, x.worked_minutes,
                       x.night_minutes, label, minutes or 0)
        if x.work_date < start:
            prev = rec
        else:
            days.append(rec)
    pending = sorted({ts.week_start for ts in db.scalars(select(Timesheet).where(
        Timesheet.company_id == cid, Timesheet.employee_id == employee.id, Timesheet.week_start.in_(_weeks(m)),
        Timesheet.status.not_in(("approved", "locked"))))})
    year_before = db.scalar(select(func.coalesce(func.sum(
        MonthlyTimeRecord.overtime_daily_minutes + MonthlyTimeRecord.overtime_weekly_minutes), 0)).where(
        MonthlyTimeRecord.employee_id == employee.id, MonthlyTimeRecord.status != "superseded",
        MonthlyTimeRecord.period_month >= date(m.year, 1, 1), MonthlyTimeRecord.period_month < m)) or 0
    settings = db.get(CompanySettings, cid)
    inp = R.MonthInput(
        month=m, contract_type=last.contract_type if last else "UZ",
        working_time_system=last.working_time_system if last else "brak", settlement_months=settlement,
        daily_norm_min=daily_norm, employed=employed, scheduled=scheduled, holidays=holidays, days=days,
        previous_day=prev if prev and prev.day_type in R.WORK_TYPES else None, pending_weeks=pending,
        year_overtime_before=int(year_before),
        overtime_limit_h=settings.overtime_annual_limit_h if settings else 150)
    return inp, last


def generate(db: Session, user: User, employee: Employee, m: date) -> MonthlyTimeRecord:
    inp, terms = build_input(db, employee, m)
    res = R.build_month(inp)
    for r in db.scalars(select(MonthlyTimeRecord).where(
            MonthlyTimeRecord.company_id == employee.company_id, MonthlyTimeRecord.employee_id == employee.id,
            MonthlyTimeRecord.period_month == m, MonthlyTimeRecord.status != "superseded")):
        r.status = "superseded"
    db.flush()
    rev = (db.scalar(select(func.max(MonthlyTimeRecord.revision)).where(
        MonthlyTimeRecord.company_id == employee.company_id, MonthlyTimeRecord.employee_id == employee.id,
        MonthlyTimeRecord.period_month == m)) or 0) + 1
    t = res.totals
    rec = MonthlyTimeRecord(
        company_id=employee.company_id, employee_id=employee.id, period_month=m, revision=rev, status="generated",
        employment_terms_id=terms.id if terms else None, contract_type=inp.contract_type,
        working_time_system=terms.working_time_system if terms else None, fte=terms.fte if terms else None,
        norm_minutes=t["norm_minutes"], worked_minutes=t["worked_minutes"], night_minutes=t["night_minutes"],
        sunday_minutes=t["sunday_minutes"], holiday_minutes=t["holiday_minutes"],
        overtime_daily_minutes=t["overtime_daily_minutes"], overtime_weekly_minutes=t["overtime_weekly_minutes"],
        overtime_50_minutes=t["overtime_50_minutes"], overtime_100_minutes=t["overtime_100_minutes"],
        absence_minutes=t["absence_minutes"], totals=t, days=res.rows, warnings=res.warnings,
        rules_version=R.RULES_VERSION, generated_by=user.id)
    db.add(rec)
    db.flush()
    return rec


def get_record(db: Session, user: User, record_id: int, own_only: bool = False) -> MonthlyTimeRecord:
    r = db.get(MonthlyTimeRecord, record_id)
    if r is None or r.company_id != user.company_id or (own_only and (
            r.employee_id != user.employee_id or r.status != "confirmed")):
        raise HTTPException(404, "Nie znaleziono ewidencji")
    return r


def confirm(db: Session, user: User, r: MonthlyTimeRecord) -> MonthlyTimeRecord:
    if r.status != "generated":
        raise HTTPException(409, "Potwierdzić można tylko aktualną, niepotwierdzoną ewidencję")
    r.status, r.confirmed_at, r.confirmed_by = "confirmed", now(), user.id
    audit(db, user, "confirm", "time_record", r.id, employee_id=r.employee_id, month=month_key(r.period_month))
    return r


def confirm_all(db: Session, user: User, m: date) -> int:
    n = 0
    for r, _ in current_records(db, user.company_id, m):
        if r.status == "generated":
            confirm(db, user, r)
            n += 1
    return n


def record_detail(db: Session, r: MonthlyTimeRecord) -> dict:
    e = db.get(Employee, r.employee_id)
    names = _names(db, {r.generated_by, r.confirmed_by})
    return {**record_item(r, e), "working_time_system": r.working_time_system,
            "fte": float(r.fte) if r.fte is not None else None, "totals": r.totals, "days": r.days,
            "warnings": r.warnings, "rules_version": r.rules_version, "generated_at": r.generated_at,
            "generated_by": names.get(r.generated_by), "confirmed_by": names.get(r.confirmed_by),
            "overtime_daily_minutes": r.overtime_daily_minutes,
            "overtime_weekly_minutes": r.overtime_weekly_minutes}


def own_records(db: Session, employee: Employee) -> list[dict]:
    return [record_item(r, employee) for r in db.scalars(select(MonthlyTimeRecord).where(
        MonthlyTimeRecord.company_id == employee.company_id, MonthlyTimeRecord.employee_id == employee.id,
        MonthlyTimeRecord.status == "confirmed").order_by(MonthlyTimeRecord.period_month.desc()).limit(36))]
