"""Tygodniowe karty czasu: zapis, wysyłka, zatwierdzanie, korekty (TIME_TRACKING_DESIGN.md §2–3)."""

from __future__ import annotations

from datetime import date, time, timedelta

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..core.audit import audit
from ..core.columns import now
from ..core.permissions import OWNER, allowed
from ..employees.models import Employee, EmploymentTerms
from ..employees.service import employee_scope, terms_on, today
from ..identity.models import User
from ..org.models import CompanySettings, PublicHoliday, WorkSchedule
from ..projects import service as project_service
from ..projects.models import Project
from . import periods, rules
from .models import TimeAllocation, Timesheet, TimesheetDay, TimesheetRevision
from .schemas import DayIn

EDITABLE_BY_EMPLOYEE = ("draft", "rejected")
MAX_WEEKS_AHEAD = 4
ABSENCE_TYPES = ("leave", "sick", "absence_excused", "absence_unexcused")  # tylko z wniosków (etap 5)


# ---------------- pomocnicze ----------------


def check_week(week_start: date) -> date:
    if week_start.isoweekday() != 1:
        raise HTTPException(422, "Tydzień karty zaczyna się w poniedziałek")
    return week_start


def week_days(week_start: date) -> list[date]:
    return [week_start + timedelta(days=i) for i in range(7)]


def own_employee(db: Session, user: User) -> Employee:
    e = db.get(Employee, user.employee_id) if user.employee_id else None
    if e is None or e.company_id != user.company_id:
        raise HTTPException(404, "Twoje konto nie jest powiązane z kartoteką pracownika")
    return e


def _scope_for_week(db: Session, user: User, week_start: date) -> set[int] | None:
    """Zakres w tygodniu karty: kierownik widzi kartę, jeśli był przełożonym w którymkolwiek końcu tygodnia
    albo jest nim dziś (zmiana zespołu w trakcie)."""
    scopes = [employee_scope(db, user, d) for d in (week_start, week_start + timedelta(days=6), today())]
    if any(s is None for s in scopes):
        return None
    return set().union(*scopes)


def _visible(db: Session, user: User, employee_id: int, week_start: date) -> bool:
    scope = _scope_for_week(db, user, week_start)
    return scope is None or employee_id in scope


def can_approve(db: Session, user: User, ts: Timesheet) -> bool:
    """Przełożony z zakresu, ADMIN albo OWNER; własnej karty nie zatwierdza nikt poza szefem."""
    if not allowed(user.role, "timesheet.approve"):
        return False
    if ts.employee_id == user.employee_id and user.role != OWNER:
        return False
    return _visible(db, user, ts.employee_id, ts.week_start)


def get_timesheet(db: Session, user: User, ts_id: int) -> Timesheet:
    ts = db.get(Timesheet, ts_id)
    if ts is None or ts.company_id != user.company_id or not _visible(db, user, ts.employee_id, ts.week_start):
        raise HTTPException(404, "Nie znaleziono karty")
    return ts


def find(db: Session, employee: Employee, week_start: date) -> Timesheet | None:
    return db.scalar(select(Timesheet).where(Timesheet.company_id == employee.company_id,
                                             Timesheet.employee_id == employee.id,
                                             Timesheet.week_start == week_start))


def _check_version(ts: Timesheet | None, version: int) -> None:
    current = ts.version if ts else 0
    if version != current:
        raise HTTPException(409, "Karta została zmieniona w innym miejscu – odśwież widok")


# ---------------- kontekst tygodnia ----------------


class WeekInfo:
    """Warunki, harmonogram i święta dla każdego dnia tygodnia jednego pracownika."""

    def __init__(self, db: Session, employee: Employee, week_start: date):
        self.week_start = week_start
        self.days = week_days(week_start)
        settings = db.get(CompanySettings, employee.company_id)
        self.night_start = settings.night_start if settings else time(22, 0)
        self.holidays = dict(db.execute(select(PublicHoliday.date, PublicHoliday.name).where(
            PublicHoliday.country == "PL", PublicHoliday.date.between(self.days[0], self.days[-1]))).all())
        self.terms: dict[date, EmploymentTerms | None] = {}
        self._sched_by_day: dict[date, WorkSchedule | None] = {}
        schedules: dict[int, WorkSchedule] = {}
        fallback: list[WorkSchedule | None] = []
        for d in self.days:
            employed = employee.cooperation_start <= d and (employee.cooperation_end is None
                                                           or employee.cooperation_end >= d)
            t = terms_on(db, employee.id, d) if employed else None
            self.terms[d] = t
            sched = None
            if t and t.schedule_id:
                if t.schedule_id not in schedules:
                    schedules[t.schedule_id] = db.get(WorkSchedule, t.schedule_id)
                sched = schedules[t.schedule_id]
            elif t and t.contract_type == "UOP":
                # umowa o pracę bez wskazanego harmonogramu → pierwszy harmonogram firmy
                if not fallback:
                    fallback.append(db.scalar(select(WorkSchedule).where(
                        WorkSchedule.company_id == employee.company_id, WorkSchedule.archived_at.is_(None))
                        .order_by(WorkSchedule.id).limit(1)))
                sched = fallback[0]
            self._sched_by_day[d] = sched
        current = [t for t in self.terms.values() if t]
        self.contract_type = current[-1].contract_type if current else None
        self.labour_code = any(t.contract_type == "UOP" for t in current)
        uop_days = [d for d in self.days if self.terms[d] and self.terms[d].contract_type == "UOP"]
        uop = self.terms[uop_days[-1]] if uop_days else None
        sched = self._sched_by_day[uop_days[-1]] if uop_days else None
        task_based = uop is not None and uop.working_time_system == "zadaniowy"
        self.daily_norm = 24 * 60 if task_based else (sched.daily_norm_min if sched else 480)
        # etat < 1 (umowa o pracę): ostrzeżenie, gdy godziny w tygodniu przekraczają wymiar etatu
        self.weekly_limit = (round(40 * 60 * float(uop.fte)) if uop is not None and not task_based
                             and float(uop.fte) < 1 else None)

    def employed(self, d: date) -> bool:
        return self.terms.get(d) is not None

    def schedule_day(self, d: date):
        s = self._sched_by_day.get(d)
        if s is None:
            return None
        return next((x for x in s.days if x.day_index == d.weekday()), None)

    def scheduled(self, d: date) -> bool:
        sd = self.schedule_day(d)
        return bool(sd and sd.is_working and d not in self.holidays and self.employed(d))

    def calendar(self) -> list[dict]:
        out = []
        for d in self.days:
            sd = self.schedule_day(d)
            working = self.scheduled(d)
            out.append({"work_date": d, "holiday": self.holidays.get(d), "employed": self.employed(d),
                        "scheduled": working, "start_time": sd.start_time if working else None,
                        "end_time": sd.end_time if working else None,
                        "break_minutes": sd.break_min if working else 0})
        return out


def _neighbour_days(db: Session, employee: Employee, week_start: date) -> tuple[TimesheetDay | None, ...]:
    def one(d: date):
        return db.scalar(select(TimesheetDay).where(
            TimesheetDay.company_id == employee.company_id, TimesheetDay.employee_id == employee.id,
            TimesheetDay.work_date == d, TimesheetDay.day_type.in_(rules.WORK_TYPES)))
    return one(week_start - timedelta(days=1)), one(week_start + timedelta(days=7))


def _as_input(d) -> rules.DayInput:
    return rules.DayInput(d.work_date, d.day_type, d.start_time, d.end_time, d.break_minutes)


def evaluate(db: Session, employee: Employee, info: WeekInfo, days: list) -> tuple[list[dict], dict[date, int]]:
    prev, _ = _neighbour_days(db, employee, info.week_start)
    ctx = rules.WeekContext(week_start=info.week_start, night_start=info.night_start, daily_norm_min=info.daily_norm,
                            labour_code=info.labour_code, holidays=info.holidays,
                            previous_day=_as_input(prev) if prev else None, weekly_limit_min=info.weekly_limit)
    warnings, overtime = rules.week_warnings([_as_input(d) for d in days], ctx)
    return [w.as_dict() for w in warnings], overtime


def _validate(db: Session, employee: Employee, info: WeekInfo, days_in: list[DayIn],
              locked: set[date] | None = None) -> list[dict]:
    """Walidacje blokujące (§2.3) i wyliczenie minut po stronie serwera. Dni z wniosków urlopowych
    (`locked`) są pomijane – zmienia się je przez wniosek."""
    days_in = [d for d in days_in if d.work_date not in (locked or set())]
    bookable = {p.id: p for p in project_service.bookable_for(db, employee.id, employee.company_id)}
    seen: set[date] = set()
    rows = []
    for d in days_in:
        if d.work_date not in info.days:
            raise HTTPException(422, f"{d.work_date:%d.%m}: dzień spoza tygodnia karty")
        if d.work_date in seen:
            raise HTTPException(422, f"{d.work_date:%d.%m}: dzień podany dwa razy")
        seen.add(d.work_date)
        if not info.employed(d.work_date):
            raise HTTPException(422, f"{d.work_date:%d.%m}: dzień poza okresem współpracy")
        if d.day_type in ABSENCE_TYPES:
            raise HTTPException(422, f"{d.work_date:%d.%m}: urlop i nieobecność wpisuje się wnioskiem "
                                     "(zakładka Urlopy)")
        if d.day_type == "holiday" and d.work_date not in info.holidays:
            raise HTTPException(422, f"{d.work_date:%d.%m}: to nie jest dzień ustawowo wolny od pracy – "
                                     "wybierz „Wolne” albo „Inne”")
        worked = night = 0
        if d.day_type in rules.WORK_TYPES:
            try:
                r = rules.compute_day(d.work_date, d.start_time, d.end_time, d.break_minutes, info.night_start)
            except rules.RuleError as exc:
                raise HTTPException(422, f"{d.work_date:%d.%m}: {exc}") from None
            worked, night = r.worked_minutes, r.night_minutes
        _check_allocations(d, worked, bookable)
        rows.append({**d.model_dump(), "worked_minutes": worked, "night_minutes": night})
    prev, nxt = _neighbour_days(db, employee, info.week_start)
    check = [_as_input(x) for x in (prev, nxt) if x] + [_as_input(d) for d in days_in]
    try:
        rules.check_overlaps(check)
    except rules.RuleError as exc:
        raise HTTPException(422, str(exc)) from None
    return sorted(rows, key=lambda r: r["work_date"])


def _check_allocations(d: DayIn, worked: int, bookable: dict) -> None:
    """Czas projektowy (§5): tylko w dniu pracy, projekty, w których pracownik jest członkiem,
    bez powtórzeń, suma nie większa niż czas pracy dnia (T-11)."""
    keys = set()
    for a in d.allocations:
        if a.category == "project" and a.project_id not in bookable:
            raise HTTPException(422, f"{d.work_date:%d.%m}: projekt niedostępny – nie jesteś jego członkiem "
                                     "albo projekt jest zamknięty")
        key = (a.category, a.project_id)
        if key in keys:
            raise HTTPException(422, f"{d.work_date:%d.%m}: ten sam projekt podany dwa razy")
        keys.add(key)
    total = sum(a.minutes for a in d.allocations)
    if total > worked:
        raise HTTPException(422, f"{d.work_date:%d.%m}: podział na projekty ({total // 60}:{total % 60:02d} h) "
                                 f"przekracza czas pracy ({worked // 60}:{worked % 60:02d} h)")


def _locked(ts: Timesheet | None) -> set[date]:
    return {d.work_date for d in ts.days if d.leave_request_id} if ts else set()


def _day_key(d) -> tuple:
    allocs = sorted((a.category, a.project_id or 0, a.minutes) for a in d.allocations)
    return (d.day_type, d.start_time, d.end_time, d.break_minutes if d.start_time else 0, tuple(allocs))


def _frozen(db: Session, employee: Employee, info: WeekInfo, ts: Timesheet | None, days_in: list[DayIn]) -> set[date]:
    """Dni tylko do odczytu: z wniosków urlopowych i z zablokowanych miesięcy. Zmiana dnia w zablokowanym
    miesiącu (dodanie, usunięcie, inne godziny) = 423."""
    for day in ts.days if ts else []:
        b = next((x for x in days_in if x.work_date == day.work_date), None)
        if day.leave_request_id and b is not None and b.day_type in rules.WORK_TYPES:
            raise HTTPException(422, f"{day.work_date:%d.%m}: dzień objęty zatwierdzonym wnioskiem urlopowym – "
                                     "nie można w nim wpisać godzin (najpierw anuluj wniosek)")
    month_locked = periods.locked_dates(db, employee.company_id, info.days)
    if month_locked:
        existing = {d.work_date: d for d in ts.days} if ts else {}
        incoming = {d.work_date: d for d in days_in}
        for day in sorted(month_locked):
            a, b = existing.get(day), incoming.get(day)
            if a is None and b is None or a is not None and a.leave_request_id:
                continue
            if a is None or b is None or _day_key(a) != _day_key(b):
                periods.check_open(db, employee.company_id, [day], f"Zmiana dnia {day:%d.%m}")
    return _locked(ts) | month_locked


def _snapshot(ts: Timesheet) -> dict:
    return {"status": ts.status, "employee_comment": ts.employee_comment, "days": [
        {"work_date": d.work_date.isoformat(), "day_type": d.day_type,
         "start_time": d.start_time.isoformat(timespec="minutes") if d.start_time else None,
         "end_time": d.end_time.isoformat(timespec="minutes") if d.end_time else None,
         "break_minutes": d.break_minutes, "worked_minutes": d.worked_minutes, "comment": d.comment,
         "allocations": [{"category": a.category, "project_id": a.project_id, "minutes": a.minutes}
                         for a in d.allocations]}
        for d in ts.days]}


def _revise(db: Session, ts: Timesheet, user: User, action: str, status_before: str | None,
            reason: str | None = None, snapshot: dict | None = None) -> None:
    last = db.scalar(select(TimesheetRevision.revision_no).where(TimesheetRevision.timesheet_id == ts.id)
                     .order_by(TimesheetRevision.revision_no.desc()).limit(1)) or 0
    db.add(TimesheetRevision(company_id=ts.company_id, timesheet_id=ts.id, revision_no=last + 1,
                             changed_by=user.id, action=action, reason=reason, status_before=status_before,
                             status_after=ts.status, snapshot=snapshot if snapshot is not None else _snapshot(ts)))


def _apply_days(db: Session, employee: Employee, info: WeekInfo, ts: Timesheet, rows: list[dict],
                frozen: set[date] | None = None) -> None:
    by_date = {d.work_date: d for d in ts.days}
    locked = {d.work_date for d in ts.days if d.leave_request_id or d.work_date in (frozen or set())}
    rows = [r for r in rows if r["work_date"] not in locked]  # dni z wniosków / zablokowane zostają bez zmian
    wanted = {r["work_date"] for r in rows} | locked
    for d in list(ts.days):
        if d.work_date not in wanted:
            ts.days.remove(d)
    db.flush()  # usunięte dni znikają przed wstawieniem nowych (unikalność dnia pracownika)
    for r in rows:
        day = by_date.get(r["work_date"])
        if day is None:
            day = TimesheetDay(company_id=ts.company_id, employee_id=employee.id, work_date=r["work_date"])
            ts.days.append(day)
        for k in ("day_type", "start_time", "end_time", "break_minutes", "worked_minutes", "night_minutes",
                  "comment"):
            setattr(day, k, r[k])
        new = [(a["category"], a["project_id"], a["minutes"], a["note"]) for a in r["allocations"]]
        if [(a.category, a.project_id, a.minutes, a.note) for a in day.allocations] != new:
            day.allocations.clear()
            db.flush()  # stare wiersze znikają przed nowymi (unikalność wiersza przydziału)
            day.allocations.extend(TimeAllocation(company_id=ts.company_id, category=c, project_id=p, minutes=m,
                                                  note=n) for c, p, m, n in new)
    ts.days.sort(key=lambda d: d.work_date)
    ts.total_minutes = sum(d.worked_minutes for d in ts.days)
    warnings, _ = evaluate(db, employee, info, ts.days)
    ts.warnings_count = len(warnings)
    ts.version += 1


# ---------------- pracownik ----------------


def check_horizon(week_start: date) -> None:
    """Karty nie wpisuje się daleko w przyszłość (literówka w roku = karta w 2030)."""
    limit = today() + timedelta(days=7 * MAX_WEEKS_AHEAD)
    if week_start > limit:
        raise HTTPException(422, f"Nie można wpisywać godzin tak daleko w przyszłość "
                                 f"(najwyżej {MAX_WEEKS_AHEAD} tygodnie naprzód)")


def save_own(db: Session, user: User, employee: Employee, week_start: date, version: int, days_in: list[DayIn],
             comment: str | None) -> Timesheet:
    check_horizon(week_start)
    ts = find(db, employee, week_start)
    _check_version(ts, version)
    if ts is not None and ts.status not in EDITABLE_BY_EMPLOYEE:
        raise HTTPException(409, "Karta jest wysłana – najpierw ją wycofaj" if ts.status == "submitted"
                            else "Karta jest zablokowana razem z miesiącem" if ts.status == "locked"
                            else "Karta jest zatwierdzona – zmiany tylko przez przełożonego")
    info = WeekInfo(db, employee, week_start)
    if not any(info.employed(d) for d in info.days):
        raise HTTPException(422, "Tydzień poza okresem współpracy")
    frozen = _frozen(db, employee, info, ts, days_in)
    rows = _validate(db, employee, info, days_in, frozen)
    if ts is None:
        ts = Timesheet(company_id=employee.company_id, employee_id=employee.id, week_start=week_start,
                       status="draft", version=0)
        db.add(ts)
        db.flush()
    before = ts.status
    snap = _snapshot(ts) if before == "rejected" else None
    ts.employee_comment = comment
    _apply_days(db, employee, info, ts, rows, frozen)
    if before == "rejected":  # pierwsza poprawka po zwrocie → wersja robocza (§3)
        ts.status = "draft"
        _revise(db, ts, user, "edit", before, snapshot=snap)
    return ts


def submit(db: Session, user: User, employee: Employee, week_start: date, version: int) -> Timesheet:
    ts = find(db, employee, week_start)
    if ts is None:
        raise HTTPException(422, "Karta jest pusta – uzupełnij dni przed wysłaniem")
    _check_version(ts, version)
    if ts.status not in EDITABLE_BY_EMPLOYEE:
        raise HTTPException(409, "Karta została już wysłana")
    info = WeekInfo(db, employee, week_start)
    filled = {d.work_date for d in ts.days}
    missing = [d for d in info.days if info.scheduled(d) and d not in filled]
    if missing:
        raise HTTPException(422, "Uzupełnij dni robocze: " + ", ".join(d.strftime("%d.%m") for d in missing)
                            + " (dla dni bez pracy wybierz „Wolne”)")
    settings = db.get(CompanySettings, employee.company_id)
    if (settings is None or settings.require_full_allocation) and project_service.bookable_for(
            db, employee.id, employee.company_id):
        short = [d.work_date for d in ts.days
                 if d.day_type in rules.WORK_TYPES and sum(a.minutes for a in d.allocations) < d.worked_minutes]
        if short:
            raise HTTPException(422, "Rozdziel cały czas pracy na projekty lub prace wewnętrzne: "
                                + ", ".join(d.strftime("%d.%m") for d in short))
    before = ts.status
    ts.status, ts.submitted_at = "submitted", now()
    ts.rejection_reason = ts.rejection_type = None
    ts.version += 1
    _revise(db, ts, user, "submit", before)
    return ts


def withdraw(db: Session, user: User, employee: Employee, week_start: date, version: int) -> Timesheet:
    ts = find(db, employee, week_start)
    if ts is None:
        raise HTTPException(404, "Nie znaleziono karty")
    _check_version(ts, version)
    if ts.status != "submitted":
        raise HTTPException(409, "Wycofać można tylko kartę wysłaną i jeszcze niezatwierdzoną")
    ts.status = "draft"
    ts.version += 1
    _revise(db, ts, user, "withdraw", "submitted")
    return ts


def prefill(db: Session, employee: Employee, week_start: date, source: str) -> list[dict]:
    """Propozycja dni (bez zapisu): wg harmonogramu albo kopia poprzedniego tygodnia (bez nieobecności)."""
    info = WeekInfo(db, employee, week_start)
    if source == "schedule":
        return [{"work_date": c["work_date"], "day_type": "work", "start_time": c["start_time"],
                 "end_time": c["end_time"], "break_minutes": c["break_minutes"], "comment": None,
                 "allocations": []}
                for c in info.calendar() if c["scheduled"] and c["start_time"] and c["end_time"]]
    prev = find(db, employee, week_start - timedelta(days=7))
    bookable = {p.id for p in project_service.bookable_for(db, employee.id, employee.company_id)}
    out = []
    for d in prev.days if prev else []:
        day = d.work_date + timedelta(days=7)
        if d.day_type in rules.WORK_TYPES + ("day_off",) and info.employed(day) and day not in info.holidays:
            allocations = [{"category": a.category, "project_id": a.project_id, "minutes": a.minutes, "note": None}
                           for a in d.allocations if a.project_id is None or a.project_id in bookable]
            out.append({"work_date": day, "day_type": d.day_type, "start_time": d.start_time,
                        "end_time": d.end_time, "break_minutes": d.break_minutes, "comment": None,
                        "allocations": allocations})
    return out


def history_own(db: Session, employee: Employee, date_from: date | None, date_to: date | None) -> list[Timesheet]:
    stmt = select(Timesheet).where(Timesheet.company_id == employee.company_id, Timesheet.employee_id == employee.id)
    # puste wersje robocze (samo otwarcie tygodnia) nie zaśmiecają historii
    stmt = stmt.where(or_(Timesheet.status != "draft", Timesheet.days.any()))
    if date_from:
        stmt = stmt.where(Timesheet.week_start >= date_from)
    if date_to:
        stmt = stmt.where(Timesheet.week_start <= date_to)
    return list(db.scalars(stmt.order_by(Timesheet.week_start.desc()).limit(60)))


# ---------------- przełożony ----------------


def _require_approver(db: Session, user: User, ts: Timesheet) -> None:
    if not can_approve(db, user, ts):
        raise HTTPException(403, "Nie możesz zatwierdzać tej karty")


def approve(db: Session, user: User, ts: Timesheet, version: int) -> Timesheet:
    _require_approver(db, user, ts)
    _check_version(ts, version)
    if ts.status != "submitted":
        raise HTTPException(409, "Zatwierdzić można tylko kartę wysłaną")
    ts.status, ts.approved_at, ts.approved_by = "approved", now(), user.id
    ts.version += 1
    _revise(db, ts, user, "approve", "submitted")
    return ts


def reject(db: Session, user: User, ts: Timesheet, version: int, reason: str, kind: str,
           days: list[date]) -> Timesheet:
    _require_approver(db, user, ts)
    _check_version(ts, version)
    if ts.status != "submitted":
        raise HTTPException(409, "Zwrócić można tylko kartę wysłaną")
    if days:
        reason = reason + " (dni: " + ", ".join(d.strftime("%d.%m") for d in sorted(days)) + ")"
    ts.status, ts.rejected_at, ts.rejected_by = "rejected", now(), user.id
    ts.rejection_reason, ts.rejection_type = reason, kind
    ts.version += 1
    _revise(db, ts, user, "reject", "submitted", reason)
    return ts


def correct(db: Session, user: User, ts: Timesheet, version: int, days_in: list[DayIn],
            reason: str | None) -> Timesheet:
    """Korekta przez przełożonego/administratora: karta wysłana lub zatwierdzona; dla zatwierdzonej – z powodem.
    Status się nie zmienia, migawka sprzed zmiany trafia do rewizji (§3)."""
    _require_approver(db, user, ts)
    _check_version(ts, version)
    if ts.status == "locked":
        raise HTTPException(423, "Karta jest zablokowana razem z miesiącem – najpierw odblokuj miesiąc (z powodem)")
    if ts.status not in ("submitted", "approved"):
        raise HTTPException(409, "Kartę w wersji roboczej poprawia pracownik")
    reason = (reason or "").strip() or None
    if ts.status == "approved" and (reason is None or len(reason) < 3):
        raise HTTPException(422, "Korekta zatwierdzonej karty wymaga powodu")
    employee = db.get(Employee, ts.employee_id)
    info = WeekInfo(db, employee, ts.week_start)
    frozen = _frozen(db, employee, info, ts, days_in)
    rows = _validate(db, employee, info, days_in, frozen)
    snap = _snapshot(ts)
    before_total = ts.total_minutes
    _apply_days(db, employee, info, ts, rows, frozen)
    _revise(db, ts, user, "correct", ts.status, reason or "korekta przed zatwierdzeniem", snapshot=snap)
    audit(db, user, "correct", "timesheet", ts.id, employee_id=ts.employee_id, week=ts.week_start.isoformat(),
          minutes_before=before_total, minutes_after=ts.total_minutes, reason=reason)
    return ts


def mark_zero(db: Session, user: User, employee_id: int, week_start: date, reason: str) -> Timesheet:
    """Karta „bez pracy” wpisana przez przełożonego za pracownika, który jej nie dostarczył (U3) – bez niej
    miesiąca nie dałoby się zablokować. Tylko dla tygodnia, w którym nie ma żadnej karty."""
    e = db.get(Employee, employee_id)
    if e is None or e.company_id != user.company_id or not _visible(db, user, e.id, week_start):
        raise HTTPException(404, "Nie znaleziono pracownika")
    if e.id == user.employee_id and user.role != OWNER:
        raise HTTPException(403, "Nie możesz zatwierdzać własnej karty")
    if week_start + timedelta(days=6) >= today():
        raise HTTPException(422, "Kartę bez pracy można wpisać dopiero po zakończeniu tygodnia")
    if find(db, e, week_start) is not None:
        raise HTTPException(409, "Ten tydzień ma już kartę")
    periods.check_open(db, e.company_id, week_days(week_start), "Wpisanie karty")
    ts = Timesheet(company_id=e.company_id, employee_id=e.id, week_start=week_start, status="approved", version=1,
                   total_minutes=0, approved_at=now(), approved_by=user.id)
    db.add(ts)
    db.flush()
    _revise(db, ts, user, "approve", None, f"karta bez pracy wpisana przez przełożonego: {reason}")
    audit(db, user, "zero_timesheet", "timesheet", ts.id, employee_id=e.id, week=week_start.isoformat(),
          reason=reason)
    return ts


def bulk_approve(db: Session, user: User, ids: list[int]) -> dict:
    """Zbiorczo tylko karty wysłane i bez ostrzeżeń – pozostałe wymagają obejrzenia."""
    approved, skipped = [], []
    for ts_id in dict.fromkeys(ids):
        ts = db.get(Timesheet, ts_id)
        if ts is None or ts.company_id != user.company_id or not _visible(db, user, ts.employee_id, ts.week_start):
            skipped.append({"id": ts_id, "reason": "nie znaleziono"})
        elif not can_approve(db, user, ts):
            skipped.append({"id": ts_id, "reason": "brak uprawnień"})
        elif ts.status != "submitted":
            skipped.append({"id": ts_id, "reason": "karta nie jest wysłana"})
        elif ts.warnings_count:
            skipped.append({"id": ts_id, "reason": "karta ma ostrzeżenia – zatwierdź pojedynczo"})
        else:
            approve(db, user, ts, ts.version)
            approved.append(ts_id)
    return {"approved": approved, "skipped": skipped}


def list_timesheets(db: Session, user: User, status: str | None, week_start: date | None,
                    employee_id: int | None, limit: int = 200, offset: int = 0) -> tuple[list[dict], int]:
    """Lista kart ze stronicowaniem; zwraca (strona, łączna liczba) – bez cichego ucinania."""
    stmt = select(Timesheet, Employee).join(Employee, Employee.id == Timesheet.employee_id).where(
        Timesheet.company_id == user.company_id)
    scope = _scope_for_week(db, user, week_start or today())
    if scope is not None:
        stmt = stmt.where(Timesheet.employee_id.in_(scope or {-1}))
    if user.employee_id and user.role != OWNER and allowed(user.role, "timesheet.approve"):
        # własne karty przełożonego (poza szefem) nie trafiają do jego kolejki zatwierdzania (B22)
        stmt = stmt.where(Timesheet.employee_id != user.employee_id)
    if status:
        stmt = stmt.where(Timesheet.status == status)
    if week_start:
        stmt = stmt.where(Timesheet.week_start == week_start)
    if employee_id:
        stmt = stmt.where(Timesheet.employee_id == employee_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    # zaległe (najstarsze) karty najpierw przy kolejce „wysłane”, w pozostałych widokach najnowsze
    order = Timesheet.week_start.asc() if status == "submitted" else Timesheet.week_start.desc()
    rows = db.execute(stmt.order_by(order, Employee.last_name, Timesheet.id).limit(limit).offset(offset)).all()
    return [list_item(ts, e) for ts, e in rows], total


def list_item(ts: Timesheet, e: Employee) -> dict:
    return {"id": ts.id, "employee_id": e.id, "employee_name": e.full_name, "week_start": ts.week_start,
            "status": ts.status, "total_minutes": ts.total_minutes, "warnings_count": ts.warnings_count,
            "submitted_at": ts.submitted_at, "version": ts.version}


def missing(db: Session, user: User, week_start: date) -> list[dict]:
    """Pracownicy z zakresu, którzy w tym tygodniu współpracują, a nie mają karty wysłanej ani zatwierdzonej."""
    end = week_start + timedelta(days=6)
    stmt = select(Employee).where(
        Employee.company_id == user.company_id, Employee.archived_at.is_(None),
        Employee.cooperation_start <= end,
        or_(Employee.cooperation_end.is_(None), Employee.cooperation_end >= week_start))
    scope = _scope_for_week(db, user, week_start)
    if scope is not None:
        scope = scope - ({user.employee_id} if user.role != OWNER else set())
        stmt = stmt.where(Employee.id.in_(scope or {-1}))
    status_by_emp = dict(db.execute(select(Timesheet.employee_id, Timesheet.status).where(
        Timesheet.company_id == user.company_id, Timesheet.week_start == week_start)).all())
    has_terms = set(db.scalars(select(EmploymentTerms.employee_id).where(
        EmploymentTerms.company_id == user.company_id, EmploymentTerms.valid_from <= end,
        or_(EmploymentTerms.valid_to.is_(None), EmploymentTerms.valid_to >= week_start))))
    out = []
    for e in db.scalars(stmt.order_by(Employee.last_name, Employee.first_name)):
        st = status_by_emp.get(e.id)
        if e.id in has_terms and st not in ("submitted", "approved", "locked"):
            out.append({"employee_id": e.id, "employee_name": e.full_name, "status": st})
    return out


# ---------------- widok karty ----------------


def detail(db: Session, user: User, employee: Employee, week_start: date, ts: Timesheet | None) -> dict:
    info = WeekInfo(db, employee, week_start)
    days = ts.days if ts else []
    warnings, overtime = evaluate(db, employee, info, days)
    names = {}
    revisions = []
    if ts:
        ids = {ts.approved_by} | set(db.scalars(select(TimesheetRevision.changed_by).where(
            TimesheetRevision.timesheet_id == ts.id)))
        names = dict(db.execute(select(User.id, User.name).where(User.id.in_([i for i in ids if i]))).all())
        revisions = [{"revision_no": r.revision_no, "changed_at": r.changed_at, "user": names.get(r.changed_by),
                      "action": r.action, "reason": r.reason, "status_before": r.status_before,
                      "status_after": r.status_after}
                     for r in db.scalars(select(TimesheetRevision).where(TimesheetRevision.timesheet_id == ts.id)
                                         .order_by(TimesheetRevision.revision_no.desc()))]
    own = employee.id == user.employee_id
    status = ts.status if ts else "draft"
    pids = {a.project_id for d in days for a in d.allocations if a.project_id}
    pnames = dict(db.execute(select(Project.id, Project.name).where(Project.id.in_(pids))).all()) if pids else {}
    return {
        "id": ts.id if ts else None, "employee_id": employee.id, "employee_name": employee.full_name,
        "week_start": week_start, "status": status, "version": ts.version if ts else 0,
        "total_minutes": ts.total_minutes if ts else 0, "night_minutes": sum(d.night_minutes for d in days),
        "employee_comment": ts.employee_comment if ts else None,
        "rejection_reason": ts.rejection_reason if ts else None,
        "rejection_type": ts.rejection_type if ts else None,
        "submitted_at": ts.submitted_at if ts else None, "approved_at": ts.approved_at if ts else None,
        "approved_by": names.get(ts.approved_by) if ts else None, "contract_type": info.contract_type,
        "days": [{"work_date": d.work_date, "day_type": d.day_type, "start_time": d.start_time,
                  "end_time": d.end_time, "break_minutes": d.break_minutes, "worked_minutes": d.worked_minutes,
                  "night_minutes": d.night_minutes, "overtime_minutes": overtime.get(d.work_date, 0),
                  "comment": d.comment, "leave_request_id": d.leave_request_id,
                  "allocations": [{"category": a.category, "project_id": a.project_id,
                                   "project_name": pnames.get(a.project_id), "minutes": a.minutes, "note": a.note}
                                  for a in d.allocations]} for d in days],
        "calendar": info.calendar(), "warnings": warnings, "revisions": revisions,
        "locked_dates": sorted(periods.locked_dates(db, employee.company_id, info.days)),
        "can_edit": own and status in EDITABLE_BY_EMPLOYEE and any(info.employed(d) for d in info.days),
        "can_approve": bool(ts) and can_approve(db, user, ts),
    }

