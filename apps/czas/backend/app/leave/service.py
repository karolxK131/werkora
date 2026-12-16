"""Wnioski urlopowe, salda, wymiar i powiązanie z kartami czasu (TIME_TRACKING_DESIGN.md §7)."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..core.audit import audit
from ..core.columns import now
from ..core.permissions import MANAGER, OWNER, allowed
from ..employees.models import Employee, EmploymentTerms
from ..employees.service import employee_scope, today
from ..identity.models import User
from ..worktime import periods, rules
from ..worktime.models import Timesheet, TimesheetDay
from ..worktime.service import WeekInfo, _revise, _snapshot
from . import accrual
from .models import LeaveEntitlement, LeaveRequest, LeaveRequestDay, LeaveType
from .seed import ensure_leave_types

ACTIVE = ("submitted", "approved")
MAX_DAYS = 366
MAX_YEARS_AHEAD = 2  # wniosek nie może sięgać dalej niż ~2 lata w przyszłość (literówka w roku)


# ---------------- słownik ----------------


def leave_types(db: Session, company_id: int) -> list[LeaveType]:
    ensure_leave_types(db, company_id)
    return list(db.scalars(select(LeaveType).where(LeaveType.company_id == company_id, LeaveType.active)
                           .order_by(LeaveType.sort_order)))


def get_type(db: Session, company_id: int, type_id: int) -> LeaveType:
    t = db.get(LeaveType, type_id)
    if t is None or t.company_id != company_id or not t.active:
        raise HTTPException(422, "Nieznany rodzaj nieobecności")
    return t


def _type_by_code(db: Session, company_id: int, code: str) -> LeaveType | None:
    ensure_leave_types(db, company_id)
    return db.scalar(select(LeaveType).where(LeaveType.company_id == company_id, LeaveType.code == code))


# ---------------- rozpisanie na dni ----------------


def plan_days(db: Session, employee: Employee, date_from: date, date_to: date, t: LeaveType,
              partial: int | None) -> list[tuple[date, int]]:
    """Dni robocze wg harmonogramu i etatu (wolne i święta pomijane) z minutami zużycia salda."""
    if date_to < date_from:
        raise HTTPException(422, "Data końcowa przed początkową")
    if (date_to - date_from).days >= MAX_DAYS:
        raise HTTPException(422, "Wniosek może obejmować najwyżej rok")
    if date_to > today() + timedelta(days=365 * MAX_YEARS_AHEAD):
        raise HTTPException(422, f"Wniosek nie może sięgać dalej niż {MAX_YEARS_AHEAD} lata w przyszłość")
    out: list[tuple[date, int]] = []
    monday = date_from - timedelta(days=date_from.weekday())
    while monday <= date_to:
        info = WeekInfo(db, employee, monday)
        for d in info.days:
            if not date_from <= d <= date_to:
                continue
            terms = info.terms.get(d)
            if terms is None:
                raise HTTPException(422, f"{d.strftime('%d.%m.%Y')}: dzień poza okresem współpracy")
            if terms.contract_type not in t.applies_to:
                raise HTTPException(422, f"„{t.name}” nie dotyczy tej formy współpracy")
            sched = info._sched_by_day.get(d)
            if sched is not None:
                if not info.scheduled(d):
                    continue
                minutes = accrual.day_usage_minutes(sched.daily_norm_min, Decimal(terms.fte))
            else:  # zlecenie bez harmonogramu: dni pn–pt poza świętami, 8 h informacyjnie
                if d.weekday() >= 5 or d in info.holidays:
                    continue
                minutes = accrual.DAY_MIN
            out.append((d, minutes))
        monday += timedelta(days=7)
    if not out:
        raise HTTPException(422, "W wybranym okresie nie ma dni roboczych")
    if partial is not None:
        if len(out) != 1 or date_from != date_to:
            raise HTTPException(422, "Część dnia można wpisać tylko dla jednego dnia")
        if partial > out[0][1]:
            raise HTTPException(422, "Część dnia dłuższa niż dzienny wymiar pracy")
        out = [(out[0][0], partial)]
    return out


# ---------------- wymiar i saldo ----------------


def _terms_in_year(db: Session, employee: Employee, year: int) -> list[EmploymentTerms]:
    return list(db.scalars(select(EmploymentTerms).where(
        EmploymentTerms.employee_id == employee.id, EmploymentTerms.valid_from <= date(year, 12, 31),
        or_(EmploymentTerms.valid_to.is_(None), EmploymentTerms.valid_to >= date(year, 1, 1)))
        .order_by(EmploymentTerms.valid_from)))


def calculate(db: Session, employee: Employee, t: LeaveType, year: int) -> tuple[int, dict] | None:
    """Wymiar roczny danego rodzaju (None – pracownikowi nie przysługuje)."""
    terms = [x for x in _terms_in_year(db, employee, year) if x.contract_type in t.applies_to]
    if not terms:
        return None
    start = max(min(x.valid_from for x in terms), employee.cooperation_start)
    ends = [x.valid_to for x in terms]
    end = None if None in ends else max(ends)
    if employee.cooperation_end and (end is None or employee.cooperation_end < end):
        end = employee.cooperation_end
    if t.code == "WYPOCZYNKOWY":
        # współpraca przed umową o pracę (np. zlecenie) liczy się do stażu (od 2026 r.), nie do proporcji roku
        earlier = accrual.months_between(employee.cooperation_start, start - timedelta(days=1))
        return accrual.annual_leave(accrual.AccrualInput(
            year=year, cooperation_start=start, cooperation_end=end, fte=Decimal(terms[-1].fte),
            prior_seniority_months=employee.prior_seniority_months + earlier,
            education_seniority_months=employee.education_seniority_months))
    if t.code == "WOLNE_UMOWNE":
        days = terms[-1].contractual_leave_days
        return accrual.contractual_leave(days, year, start, end) if days else None
    return None


def _used(db: Session, employee: Employee, type_ids: list[int], year: int, statuses: tuple[str, ...],
          exclude_request: int | None = None) -> tuple[int, int]:
    """(minuty, liczba dni) z wniosków w danym roku."""
    stmt = (select(func.coalesce(func.sum(LeaveRequestDay.minutes), 0), func.count(LeaveRequestDay.id))
            .join(LeaveRequest, LeaveRequest.id == LeaveRequestDay.leave_request_id)
            .where(LeaveRequest.employee_id == employee.id, LeaveRequest.leave_type_id.in_(type_ids),
                   LeaveRequest.status.in_(statuses),
                   LeaveRequestDay.work_date.between(date(year, 1, 1), date(year, 12, 31))))
    if exclude_request:
        stmt = stmt.where(LeaveRequest.id != exclude_request)
    m, n = db.execute(stmt).one()
    return int(m), int(n)


def entitlement(db: Session, employee: Employee, t: LeaveType, year: int, create: bool = True
                ) -> LeaveEntitlement | None:
    """Wymiar z bazy; gdy go brak – wyliczony i zapisany jako `calculated` (kadry go potwierdzają)."""
    e = db.scalar(select(LeaveEntitlement).where(
        LeaveEntitlement.employee_id == employee.id, LeaveEntitlement.leave_type_id == t.id,
        LeaveEntitlement.year == year))
    if e is not None or not create:
        return e
    res = calculate(db, employee, t, year)
    if res is None:
        return None
    minutes, calc = res
    e = LeaveEntitlement(company_id=employee.company_id, employee_id=employee.id, leave_type_id=t.id, year=year,
                         entitled_minutes=minutes, calculation=calc)
    db.add(e)
    db.flush()
    return e


def _consuming(db: Session, t: LeaveType) -> list[int]:
    """Rodzaje zużywające saldo danego rodzaju (wypoczynkowy ← na żądanie)."""
    ids = [t.id] + list(db.scalars(select(LeaveType.id).where(
        LeaveType.company_id == t.company_id, LeaveType.consumes_type_code == t.code)))
    return ids


def carried(db: Session, employee: Employee, t: LeaveType, ent: LeaveEntitlement) -> int:
    """U4: urlop zaległy. Gdy system ma wymiar z poprzedniego roku – liczony na bieżąco z jego salda;
    gdy nie ma (start systemu) – wartość wpisana przez kadry."""
    if t.code != "WYPOCZYNKOWY":
        return ent.carried_over_minutes
    prev = entitlement(db, employee, t, ent.year - 1, create=False)
    if prev is None:
        return ent.carried_over_minutes
    used, _ = _used(db, employee, _consuming(db, t), ent.year - 1, ("approved",))
    return max(0, prev.entitled_minutes + carried(db, employee, t, prev) + prev.adjustment_minutes - used)


def balance(db: Session, employee: Employee, t: LeaveType, year: int, exclude_request: int | None = None
            ) -> dict | None:
    if t.has_entitlement:
        e = entitlement(db, employee, t, year)
        if e is None:
            return None
        ids = _consuming(db, t)
        used, _ = _used(db, employee, ids, year, ("approved",), exclude_request)
        planned, _ = _used(db, employee, ids, year, ("submitted",), exclude_request)
        carry = carried(db, employee, t, e)
        total = e.entitled_minutes + carry + e.adjustment_minutes
        return {"leave_type_id": t.id, "code": t.code, "name": t.name, "unit": "minutes", "year": year,
                "entitled_minutes": e.entitled_minutes, "carried_over_minutes": carry,
                "adjustment_minutes": e.adjustment_minutes, "used_minutes": used, "planned_minutes": planned,
                "remaining_minutes": total - used - planned, "status": e.status,
                "day_minutes": _day_minutes(db, employee)}
    if t.annual_limit_days is not None:
        _, used = _used(db, employee, [t.id], year, ("approved",), exclude_request)
        _, planned = _used(db, employee, [t.id], year, ("submitted",), exclude_request)
        limit = float(t.annual_limit_days)
        return {"leave_type_id": t.id, "code": t.code, "name": t.name, "unit": "days", "year": year,
                "limit_days": limit, "used_days": used, "planned_days": planned,
                "remaining_days": limit - used - planned}
    return None


def _day_minutes(db: Session, employee: Employee) -> int:
    """Ile minut ma dzień urlopu pracownika (do prezentacji salda w dniach)."""
    from ..employees.service import terms_on

    t = terms_on(db, employee.id, today()) or (employee.terms[-1] if employee.terms else None)
    return accrual.day_usage_minutes(accrual.DAY_MIN, Decimal(t.fte)) if t else accrual.DAY_MIN


def balances(db: Session, employee: Employee, year: int) -> list[dict]:
    out = []
    contracts = {x.contract_type for x in _terms_in_year(db, employee, year)}
    for t in leave_types(db, employee.company_id):
        if not contracts & set(t.applies_to):
            continue
        b = balance(db, employee, t, year)
        if b is not None:
            out.append(b)
    return out


def _check_balance(db: Session, employee: Employee, t: LeaveType, days: list[tuple[date, int]],
                   exclude_request: int | None = None) -> None:
    targets = [t]
    if t.consumes_type_code:
        parent = _type_by_code(db, t.company_id, t.consumes_type_code)
        if parent:
            targets.append(parent)
    by_year: dict[int, list[tuple[date, int]]] = defaultdict(list)
    for d, m in days:
        by_year[d.year].append((d, m))
    for year, items in by_year.items():
        for target in targets:
            b = balance(db, employee, target, year, exclude_request)
            if target.has_entitlement:
                if b is None:
                    raise HTTPException(422, f"Brak wymiaru „{target.name}” na rok {year}")
                need = sum(m for _, m in items)
                if need > b["remaining_minutes"]:
                    raise HTTPException(422, f"Za mało dni „{target.name}”: pozostało {_fmt(b['remaining_minutes'])}, "
                                             f"wniosek {_fmt(need)}")
            elif b is not None and target is t and len(items) > b["remaining_days"]:
                raise HTTPException(422, f"Limit „{t.name}” w roku {year}: pozostało dni {b['remaining_days']:g}")


def _fmt(minutes: int) -> str:
    h, m = divmod(minutes, 60)
    return f"{h}:{m:02d} h"


# ---------------- kontrola konfliktów ----------------


def _check_conflicts(db: Session, employee: Employee, days: list[tuple[date, int]],
                     exclude_request: int | None = None) -> None:
    dates = [d for d, _ in days]
    stmt = (select(LeaveRequestDay.work_date).join(LeaveRequest)
            .where(LeaveRequest.employee_id == employee.id, LeaveRequest.status.in_(ACTIVE),
                   LeaveRequestDay.work_date.in_(dates)))
    if exclude_request:
        stmt = stmt.where(LeaveRequest.id != exclude_request)
    clash = sorted(set(db.scalars(stmt)))
    if clash:
        raise HTTPException(409, "Na te dni jest już wniosek: " + ", ".join(d.strftime("%d.%m") for d in clash))
    worked = sorted(db.scalars(select(TimesheetDay.work_date).where(
        TimesheetDay.employee_id == employee.id, TimesheetDay.work_date.in_(dates),
        TimesheetDay.day_type.in_(rules.WORK_TYPES))))
    if worked:
        raise HTTPException(409, "W karcie czasu są wpisane godziny pracy: "
                            + ", ".join(d.strftime("%d.%m") for d in worked) + " – najpierw popraw kartę")


# ---------------- karta czasu ----------------


def _apply_to_timesheets(db: Session, actor: User, req: LeaveRequest) -> None:
    """Zatwierdzony wniosek → dni nieobecności w kartach (tylko do odczytu dla pracownika)."""
    periods.check_open(db, req.company_id, [d.work_date for d in req.days], "Zmiana nieobecności")
    t = req.leave_type
    by_week: dict[date, list[LeaveRequestDay]] = defaultdict(list)
    for d in req.days:
        by_week[d.work_date - timedelta(days=d.work_date.weekday())].append(d)
    for monday, days in by_week.items():
        ts = db.scalar(select(Timesheet).where(Timesheet.employee_id == req.employee_id,
                                               Timesheet.week_start == monday))
        if ts is None:
            ts = Timesheet(company_id=req.company_id, employee_id=req.employee_id, week_start=monday,
                           status="draft", version=0)
            db.add(ts)
            db.flush()
        snap = _snapshot(ts)
        existing = {x.work_date: x for x in ts.days}
        for d in days:
            row = existing.get(d.work_date)
            if row is None:
                row = TimesheetDay(company_id=req.company_id, employee_id=req.employee_id, work_date=d.work_date)
                ts.days.append(row)
            row.day_type, row.start_time, row.end_time = t.timesheet_day_type, None, None
            row.break_minutes = row.worked_minutes = row.night_minutes = 0
            row.leave_request_id = req.id
            row.comment = t.name
            row.allocations.clear()
        ts.days.sort(key=lambda x: x.work_date)
        ts.total_minutes = sum(x.worked_minutes for x in ts.days)
        ts.version += 1
        if ts.status in ("submitted", "approved"):
            _revise(db, ts, actor, "leave", ts.status, f"{t.name}: wniosek zatwierdzony", snapshot=snap)


def _remove_from_timesheets(db: Session, actor: User, req: LeaveRequest) -> None:
    rows = list(db.scalars(select(TimesheetDay).where(TimesheetDay.leave_request_id == req.id)))
    periods.check_open(db, req.company_id, [r.work_date for r in rows], "Anulowanie nieobecności")
    sheets = {r.timesheet_id for r in rows}
    for ts_id in sheets:
        ts = db.get(Timesheet, ts_id)
        snap = _snapshot(ts)
        for r in [x for x in ts.days if x.leave_request_id == req.id]:
            ts.days.remove(r)
        ts.version += 1
        if ts.status in ("submitted", "approved"):
            _revise(db, ts, actor, "leave", ts.status, f"{req.leave_type.name}: wniosek anulowany", snapshot=snap)


# ---------------- wnioski ----------------


def _scope(db: Session, user: User, req_or_day: date) -> set[int] | None:
    scopes = [employee_scope(db, user, req_or_day), employee_scope(db, user, today())]
    return None if any(s is None for s in scopes) else set().union(*scopes)


def get_request(db: Session, user: User, req_id: int) -> LeaveRequest:
    r = db.get(LeaveRequest, req_id)
    if r is None or r.company_id != user.company_id:
        raise HTTPException(404, "Nie znaleziono wniosku")
    scope = _scope(db, user, r.date_from)
    if scope is not None and r.employee_id not in scope:
        raise HTTPException(404, "Nie znaleziono wniosku")
    return r


def can_decide(db: Session, user: User, r: LeaveRequest) -> bool:
    if not allowed(user.role, "leave.approve"):
        return False
    if r.employee_id == user.employee_id and user.role != OWNER:
        return False
    scope = _scope(db, user, r.date_from)
    return scope is None or r.employee_id in scope


def preview(db: Session, employee: Employee, t: LeaveType, date_from: date, date_to: date,
            partial: int | None) -> dict:
    days = plan_days(db, employee, date_from, date_to, t, partial)
    b = balance(db, employee, t, date_from.year)
    parent = _type_by_code(db, t.company_id, t.consumes_type_code) if t.consumes_type_code else None
    pb = balance(db, employee, parent, date_from.year) if parent else None
    total = sum(m for _, m in days)
    return {"days": [{"work_date": d, "minutes": m} for d, m in days], "total_minutes": total,
            "working_days": len(days), "balance": b, "consumes_balance": pb}


def create_request(db: Session, actor: User, employee: Employee, t: LeaveType, date_from: date, date_to: date,
                   partial: int | None, reason: str | None, staff: bool) -> LeaveRequest:
    if t.staff_only and not staff:
        raise HTTPException(403, f"„{t.name}” wpisują kadry")
    days = plan_days(db, employee, date_from, date_to, t, partial)
    periods.check_open(db, employee.company_id, [d for d, _ in days], "Wniosek")
    _check_conflicts(db, employee, days)
    _check_balance(db, employee, t, days)
    auto = staff or not t.requires_approval
    r = LeaveRequest(company_id=employee.company_id, employee_id=employee.id, leave_type_id=t.id,
                     date_from=date_from, date_to=date_to, partial_minutes=partial,
                     total_minutes=sum(m for _, m in days), reason=reason, created_by=actor.id,
                     status="approved" if auto else "submitted")
    r.leave_type = t
    r.days = [LeaveRequestDay(company_id=employee.company_id, employee_id=employee.id, work_date=d, minutes=m)
              for d, m in days]
    db.add(r)
    db.flush()
    if auto:
        r.decided_by, r.decided_at = actor.id, now()
        _apply_to_timesheets(db, actor, r)
    audit(db, actor, "create", "leave_request", r.id, employee_id=employee.id, type=t.code,
          date_from=date_from.isoformat(), date_to=date_to.isoformat(), status=r.status)
    return r


def approve(db: Session, actor: User, r: LeaveRequest) -> LeaveRequest:
    if not can_decide(db, actor, r):
        raise HTTPException(403, "Nie możesz rozpatrzyć tego wniosku")
    if r.status != "submitted":
        raise HTTPException(409, "Rozpatrzyć można tylko wniosek złożony")
    employee = db.get(Employee, r.employee_id)
    days = [(d.work_date, d.minutes) for d in r.days]
    _check_conflicts(db, employee, days, exclude_request=r.id)
    _check_balance(db, employee, r.leave_type, days, exclude_request=r.id)
    r.status, r.decided_by, r.decided_at = "approved", actor.id, now()
    _apply_to_timesheets(db, actor, r)
    audit(db, actor, "approve", "leave_request", r.id, employee_id=r.employee_id)
    return r


def reject(db: Session, actor: User, r: LeaveRequest, comment: str) -> LeaveRequest:
    if not can_decide(db, actor, r):
        raise HTTPException(403, "Nie możesz rozpatrzyć tego wniosku")
    if r.status != "submitted":
        raise HTTPException(409, "Rozpatrzyć można tylko wniosek złożony")
    r.status, r.decided_by, r.decided_at, r.decision_comment = "rejected", actor.id, now(), comment
    audit(db, actor, "reject", "leave_request", r.id, employee_id=r.employee_id, comment=comment)
    return r


def cancel(db: Session, actor: User, r: LeaveRequest, comment: str | None) -> LeaveRequest:
    """Pracownik: złożony albo zatwierdzony przed rozpoczęciem. Przełożony / kadry: także rozpoczęty (z powodem)."""
    own = r.employee_id == actor.employee_id
    staff = can_decide(db, actor, r) or allowed(actor.role, "leave.record")
    if r.status not in ACTIVE:
        raise HTTPException(409, "Wniosek nie jest aktywny")
    started = r.date_from <= today()
    if not staff:
        if not own:
            raise HTTPException(403, "Brak uprawnień")
        if r.status == "approved" and started:
            raise HTTPException(409, "Urlop już się rozpoczął – anulować może przełożony")
    elif not own and r.status == "approved" and not (comment or "").strip():
        raise HTTPException(422, "Podaj powód anulowania")
    was = r.status
    r.status, r.decision_comment = "cancelled", (comment or "").strip() or r.decision_comment
    if was == "approved":
        _remove_from_timesheets(db, actor, r)
    audit(db, actor, "cancel", "leave_request", r.id, employee_id=r.employee_id, was=was, comment=comment)
    return r


def list_requests(db: Session, user: User, status: str | None, employee_id: int | None,
                  year: int | None) -> list[LeaveRequest]:
    stmt = select(LeaveRequest).where(LeaveRequest.company_id == user.company_id)
    scope = _scope(db, user, today())
    if scope is not None:
        stmt = stmt.where(LeaveRequest.employee_id.in_(scope or {-1}))
    if status:
        stmt = stmt.where(LeaveRequest.status == status)
    if employee_id:
        stmt = stmt.where(LeaveRequest.employee_id == employee_id)
    if year:
        stmt = stmt.where(LeaveRequest.date_to >= date(year, 1, 1), LeaveRequest.date_from <= date(year, 12, 31))
    return list(db.scalars(stmt.order_by(LeaveRequest.date_from.desc()).limit(300)))


def request_out(db: Session, user: User, r: LeaveRequest, names: dict[int, str] | None = None) -> dict:
    e = db.get(Employee, r.employee_id)
    decided = db.get(User, r.decided_by) if r.decided_by else None
    b = None
    if r.status == "submitted" and (r.leave_type.has_entitlement or r.leave_type.consumes_type_code
                                    or r.leave_type.annual_limit_days is not None):
        t = r.leave_type
        if t.consumes_type_code:
            t = _type_by_code(db, r.company_id, t.consumes_type_code) or t
        b = balance(db, e, t, r.date_from.year)
    return {"id": r.id, "employee_id": r.employee_id, "employee_name": e.full_name, "leave_type_id": r.leave_type_id,
            "leave_type": r.leave_type.name, "code": r.leave_type.code, "date_from": r.date_from,
            "date_to": r.date_to, "partial_minutes": r.partial_minutes, "total_minutes": r.total_minutes,
            "working_days": len(r.days), "status": r.status, "reason": r.reason,
            "decision_comment": r.decision_comment, "decided_by": decided.name if decided else None,
            "decided_at": r.decided_at, "created_at": r.created_at, "balance": b,
            "can_decide": r.status == "submitted" and can_decide(db, user, r),
            "can_cancel": r.status in ACTIVE and (
                (r.employee_id == user.employee_id and not (r.status == "approved" and r.date_from <= today()))
                or can_decide(db, user, r) or allowed(user.role, "leave.record"))}


# ---------------- kalendarz ----------------


def calendar(db: Session, user: User, date_from: date, date_to: date) -> list[dict]:
    """Nieobecności w okresie. Pracownik widzi współpracowników z zespołu bez rodzaju nieobecności."""
    stmt = (select(LeaveRequest, Employee).join(Employee, Employee.id == LeaveRequest.employee_id)
            .where(LeaveRequest.company_id == user.company_id, LeaveRequest.status.in_(ACTIVE),
                   LeaveRequest.date_to >= date_from, LeaveRequest.date_from <= date_to))
    scope = _scope(db, user, date_from)
    team_mates: set[int] = set()
    if scope is not None and user.role != MANAGER and user.employee_id:
        from ..employees.service import terms_on

        mine = terms_on(db, user.employee_id, today())
        if mine and mine.team_id:
            team_mates = set(db.scalars(select(EmploymentTerms.employee_id).where(
                EmploymentTerms.team_id == mine.team_id, EmploymentTerms.valid_from <= today(),
                or_(EmploymentTerms.valid_to.is_(None), EmploymentTerms.valid_to >= today()))))
    out = []
    for r, e in db.execute(stmt.order_by(LeaveRequest.date_from, Employee.last_name)).all():
        full = scope is None or r.employee_id in scope
        if not full and not (r.employee_id in team_mates and r.status == "approved"):
            continue
        out.append({"id": r.id if full else None, "employee_id": e.id, "employee_name": e.full_name,
                    "date_from": r.date_from, "date_to": r.date_to, "status": r.status,
                    "leave_type": r.leave_type.name if full else None})
    return out


# ---------------- wymiar – kadry ----------------


def recalculate(db: Session, actor: User, year: int, employee_ids: list[int] | None) -> dict:
    """Przeliczenie wymiaru (status `calculated`); potwierdzone wymiary zostają bez zmian."""
    stmt = select(Employee).where(Employee.company_id == actor.company_id, Employee.archived_at.is_(None))
    if employee_ids:
        stmt = stmt.where(Employee.id.in_(employee_ids))
    types = [t for t in leave_types(db, actor.company_id) if t.has_entitlement]
    done, skipped = 0, 0
    for e in db.scalars(stmt):
        for t in types:
            ent = entitlement(db, e, t, year, create=False)
            if ent is not None and ent.status == "confirmed":
                skipped += 1
                continue
            res = calculate(db, e, t, year)
            if res is None:
                continue
            if ent is None:
                entitlement(db, e, t, year)
            else:
                ent.entitled_minutes, ent.calculation = res
            done += 1
    audit(db, actor, "recalculate", "leave_entitlement", None, year=year, updated=done, skipped=skipped)
    return {"updated": done, "skipped_confirmed": skipped}


def entitlements(db: Session, user: User, year: int, employee_id: int | None) -> list[dict]:
    stmt = select(Employee).where(Employee.company_id == user.company_id, Employee.archived_at.is_(None))
    if employee_id:
        stmt = stmt.where(Employee.id == employee_id)
    types = [t for t in leave_types(db, user.company_id) if t.has_entitlement]
    out = []
    for e in db.scalars(stmt.order_by(Employee.last_name, Employee.first_name)):
        for t in types:
            ent = entitlement(db, e, t, year)
            if ent is None:
                continue
            b = balance(db, e, t, year)
            out.append({"id": ent.id, "employee_id": e.id, "employee_name": e.full_name, "leave_type": t.name,
                        "code": t.code, "year": year, "entitled_minutes": ent.entitled_minutes,
                        "carried_over_minutes": b["carried_over_minutes"],
                        "carry_manual": entitlement(db, e, t, year - 1, create=False) is None,
                        "adjustment_minutes": ent.adjustment_minutes, "adjustment_reason": ent.adjustment_reason,
                        "used_minutes": b["used_minutes"], "planned_minutes": b["planned_minutes"],
                        "remaining_minutes": b["remaining_minutes"], "day_minutes": b["day_minutes"],
                        "status": ent.status, "calculation": ent.calculation})
    return out


def update_entitlement(db: Session, actor: User, ent_id: int, adjustment: int | None, reason: str | None,
                       carried_over: int | None, confirm: bool | None) -> LeaveEntitlement:
    ent = db.get(LeaveEntitlement, ent_id)
    if ent is None or ent.company_id != actor.company_id:
        raise HTTPException(404, "Nie znaleziono wymiaru")
    changes: dict = {}
    if adjustment is not None or carried_over is not None:
        if not (reason or "").strip():
            raise HTTPException(422, "Korekta wymiaru wymaga powodu")
        if adjustment is not None:
            changes["adjustment_minutes"] = [ent.adjustment_minutes, adjustment]
            ent.adjustment_minutes = adjustment
        if carried_over is not None:
            t = db.get(LeaveType, ent.leave_type_id)
            if t.code != "WYPOCZYNKOWY" or db.scalar(select(LeaveEntitlement.id).where(
                    LeaveEntitlement.employee_id == ent.employee_id, LeaveEntitlement.leave_type_id == t.id,
                    LeaveEntitlement.year == ent.year - 1)):
                raise HTTPException(422, "Urlop zaległy wynika z poprzedniego roku w systemie – użyj korekty")
            changes["carried_over_minutes"] = [ent.carried_over_minutes, carried_over]
            ent.carried_over_minutes = carried_over
        ent.adjustment_reason = reason.strip()
        ent.status, ent.confirmed_by, ent.confirmed_at = "calculated", None, None
    if confirm is not None:
        ent.status = "confirmed" if confirm else "calculated"
        ent.confirmed_by, ent.confirmed_at = (actor.id, now()) if confirm else (None, None)
        changes["status"] = ent.status
    audit(db, actor, "update", "leave_entitlement", ent.id, employee_id=ent.employee_id, reason=reason, **changes)
    return ent
