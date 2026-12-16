from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..core.security import require
from ..employees.models import Employee
from ..identity.models import User
from . import service
from .schemas import (
    BulkApproveIn,
    BulkResult,
    CorrectionIn,
    DayOut,
    MissingItem,
    PrefillIn,
    RejectIn,
    TimesheetListItem,
    TimesheetOut,
    VersionIn,
    WeekIn,
    ZeroWeekIn,
)

me = APIRouter(prefix="/api/v1/me/timesheets", tags=["karty czasu"])
router = APIRouter(prefix="/api/v1/timesheets", tags=["karty czasu"])

StatusQ = Query(default=None, pattern="^(draft|submitted|approved|rejected|locked)$")


def _own_detail(db: Session, user: User, week_start: date) -> dict:
    e = service.own_employee(db, user)
    db.expire_all()
    return service.detail(db, user, e, week_start, service.find(db, e, week_start))


# ---------------- pracownik: własne karty ----------------


@me.get("", response_model=list[TimesheetListItem])
def my_history(date_from: date | None = Query(default=None, alias="from"),
               date_to: date | None = Query(default=None, alias="to"),
               user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    e = service.own_employee(db, user)
    return [service.list_item(ts, e) for ts in service.history_own(db, e, date_from, date_to)]


@me.get("/{week_start}", response_model=TimesheetOut)
def my_week(week_start: date, user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    """Karta tygodnia – gdy jeszcze nie istnieje, pusta wersja robocza z kalendarzem (harmonogram, święta)."""
    service.check_week(week_start)
    return _own_detail(db, user, week_start)


@me.put("/{week_start}", response_model=TimesheetOut)
def save_week(week_start: date, body: WeekIn, user: User = Depends(require("authenticated")),
              db: Session = Depends(get_db)):
    service.check_week(week_start)
    e = service.own_employee(db, user)
    try:
        service.save_own(db, user, e, week_start, body.version, body.days, body.employee_comment)
        db.commit()
    except IntegrityError:  # równoległy pierwszy zapis tego samego tygodnia (dwie karty przeglądarki)
        db.rollback()
        raise HTTPException(409, "Karta została zmieniona w innym miejscu – odśwież widok") from None
    return _own_detail(db, user, week_start)


@me.post("/{week_start}/prefill", response_model=list[DayOut])
def prefill(week_start: date, body: PrefillIn, user: User = Depends(require("authenticated")),
            db: Session = Depends(get_db)):
    """Propozycja dni bez zapisu: wg harmonogramu albo z poprzedniego tygodnia."""
    service.check_week(week_start)
    e = service.own_employee(db, user)
    return [{**d, "worked_minutes": 0, "night_minutes": 0} for d in service.prefill(db, e, week_start, body.source)]


@me.post("/{week_start}/submit", response_model=TimesheetOut)
def submit(week_start: date, body: VersionIn, user: User = Depends(require("authenticated")),
           db: Session = Depends(get_db)):
    service.check_week(week_start)
    service.submit(db, user, service.own_employee(db, user), week_start, body.version)
    db.commit()
    return _own_detail(db, user, week_start)


@me.post("/{week_start}/withdraw", response_model=TimesheetOut)
def withdraw(week_start: date, body: VersionIn, user: User = Depends(require("authenticated")),
             db: Session = Depends(get_db)):
    service.check_week(week_start)
    service.withdraw(db, user, service.own_employee(db, user), week_start, body.version)
    db.commit()
    return _own_detail(db, user, week_start)


# ---------------- przełożony / kadry ----------------


def _detail(db: Session, user: User, ts) -> dict:
    db.expire_all()
    ts = service.get_timesheet(db, user, ts.id)
    return service.detail(db, user, db.get(Employee, ts.employee_id), ts.week_start, ts)


@router.get("", response_model=list[TimesheetListItem])
def list_timesheets(response: Response, status: str | None = StatusQ, week_start: date | None = None,
                    employee_id: int | None = None, limit: int = Query(default=200, ge=1, le=500),
                    offset: int = Query(default=0, ge=0),
                    user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    """Karty w zakresie użytkownika (pracownik – własne, kierownik – zespół, kadry – firma).
    Stronicowanie: `limit`/`offset`; łączna liczba w nagłówku `X-Total-Count`."""
    items, total = service.list_timesheets(db, user, status, week_start, employee_id, limit, offset)
    response.headers["X-Total-Count"] = str(total)
    return items


@router.get("/missing", response_model=list[MissingItem])
def missing(week_start: date, user: User = Depends(require("timesheet.approve")), db: Session = Depends(get_db)):
    service.check_week(week_start)
    return service.missing(db, user, week_start)


@router.post("/zero", response_model=TimesheetOut, status_code=201)
def zero_week(body: ZeroWeekIn, user: User = Depends(require("timesheet.approve")), db: Session = Depends(get_db)):
    """Karta „bez pracy” za pracownika, który nie dostarczył karty (odblokowuje zamknięcie miesiąca)."""
    service.check_week(body.week_start)
    ts = service.mark_zero(db, user, body.employee_id, body.week_start, body.reason.strip())
    db.commit()
    return _detail(db, user, ts)


@router.post("/bulk-approve", response_model=BulkResult)
def bulk_approve(body: BulkApproveIn, user: User = Depends(require("timesheet.approve")),
                 db: Session = Depends(get_db)):
    result = service.bulk_approve(db, user, body.ids)
    db.commit()
    return result


@router.get("/{ts_id}", response_model=TimesheetOut)
def get_timesheet(ts_id: int, user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    return _detail(db, user, service.get_timesheet(db, user, ts_id))


@router.post("/{ts_id}/approve", response_model=TimesheetOut)
def approve(ts_id: int, body: VersionIn, user: User = Depends(require("timesheet.approve")),
            db: Session = Depends(get_db)):
    ts = service.approve(db, user, service.get_timesheet(db, user, ts_id), body.version)
    db.commit()
    return _detail(db, user, ts)


@router.post("/{ts_id}/reject", response_model=TimesheetOut)
def reject(ts_id: int, body: RejectIn, user: User = Depends(require("timesheet.approve")),
           db: Session = Depends(get_db)):
    ts = service.reject(db, user, service.get_timesheet(db, user, ts_id), body.version, body.reason.strip(),
                        body.type, body.days)
    db.commit()
    return _detail(db, user, ts)


@router.put("/{ts_id}", response_model=TimesheetOut)
def correct(ts_id: int, body: CorrectionIn, user: User = Depends(require("timesheet.approve")),
            db: Session = Depends(get_db)):
    ts = service.correct(db, user, service.get_timesheet(db, user, ts_id), body.version, body.days, body.reason)
    db.commit()
    return _detail(db, user, ts)
