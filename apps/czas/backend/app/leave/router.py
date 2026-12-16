from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..core.security import require
from ..employees.service import get_employee
from ..identity.models import User
from ..worktime.service import own_employee
from . import service
from .schemas import (
    CalendarItem,
    CancelIn,
    CommentIn,
    EntitlementOut,
    EntitlementPatch,
    LeaveTypeOut,
    PreviewOut,
    RecalculateIn,
    RequestIn,
    RequestOut,
    StaffRequestIn,
)

me = APIRouter(prefix="/api/v1/me/leave", tags=["urlopy"])
router = APIRouter(prefix="/api/v1/leave", tags=["urlopy"])

StatusQ = Query(default=None, pattern="^(submitted|approved|rejected|cancelled)$")


def _out(db: Session, user: User, r) -> dict:
    db.refresh(r)
    return service.request_out(db, user, r)


# ---------------- pracownik ----------------


@me.get("/balances")
def my_balances(year: int = Query(default_factory=lambda: date.today().year, ge=2000, le=2100),
                user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    """Salda własne: wymiar, przeniesienie, korekta, wykorzystane, zaplanowane, pozostało (minuty / dni)."""
    out = service.balances(db, own_employee(db, user), year)
    db.commit()  # wymiar wyliczony przy pierwszym odczycie zostaje zapisany (status „calculated”)
    return out


@me.get("/requests", response_model=list[RequestOut])
def my_requests(year: int | None = None, user: User = Depends(require("authenticated")),
                db: Session = Depends(get_db)):
    e = own_employee(db, user)
    return [service.request_out(db, user, r) for r in service.list_requests(db, user, None, e.id, year)]


@me.post("/requests/preview", response_model=PreviewOut)
def my_preview(body: RequestIn, user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    """Rozpisanie na dni i wpływ na saldo – bez zapisu."""
    e = own_employee(db, user)
    t = service.get_type(db, user.company_id, body.leave_type_id)
    if t.staff_only:
        raise HTTPException(403, f"„{t.name}” wpisują kadry")
    out = service.preview(db, e, t, body.date_from, body.date_to, body.partial_minutes)
    db.commit()
    return out


@me.post("/requests", response_model=RequestOut, status_code=201)
def my_create(body: RequestIn, user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    e = own_employee(db, user)
    t = service.get_type(db, user.company_id, body.leave_type_id)
    r = service.create_request(db, user, e, t, body.date_from, body.date_to, body.partial_minutes,
                               body.reason, staff=False)
    db.commit()
    return _out(db, user, r)


# ---------------- przełożony / kadry ----------------


@router.get("/types", response_model=list[LeaveTypeOut])
def types(user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    out = service.leave_types(db, user.company_id)
    db.commit()
    return out


@router.get("/requests", response_model=list[RequestOut])
def list_requests(status: str | None = StatusQ, employee_id: int | None = None, year: int | None = None,
                  user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    """Wnioski w zakresie użytkownika (pracownik – własne, kierownik – zespół, kadry – firma)."""
    return [service.request_out(db, user, r) for r in service.list_requests(db, user, status, employee_id, year)]


@router.post("/requests", response_model=RequestOut, status_code=201)
def staff_create(body: StaffRequestIn, user: User = Depends(require("leave.record")),
                 db: Session = Depends(get_db)):
    """Wpis w imieniu pracownika (choroba, nieobecność, urlop) – od razu zatwierdzony."""
    e = get_employee(db, user, body.employee_id)
    t = service.get_type(db, user.company_id, body.leave_type_id)
    r = service.create_request(db, user, e, t, body.date_from, body.date_to, body.partial_minutes,
                               body.reason, staff=True)
    db.commit()
    return _out(db, user, r)


@router.post("/requests/preview", response_model=PreviewOut)
def staff_preview(body: StaffRequestIn, user: User = Depends(require("leave.record")),
                  db: Session = Depends(get_db)):
    e = get_employee(db, user, body.employee_id)
    t = service.get_type(db, user.company_id, body.leave_type_id)
    if t.staff_only:
        raise HTTPException(403, f"„{t.name}” wpisują kadry")
    out = service.preview(db, e, t, body.date_from, body.date_to, body.partial_minutes)
    db.commit()
    return out


@router.post("/requests/{req_id}/approve", response_model=RequestOut)
def approve(req_id: int, user: User = Depends(require("leave.approve")), db: Session = Depends(get_db)):
    r = service.approve(db, user, service.get_request(db, user, req_id))
    db.commit()
    return _out(db, user, r)


@router.post("/requests/{req_id}/reject", response_model=RequestOut)
def reject(req_id: int, body: CommentIn, user: User = Depends(require("leave.approve")),
           db: Session = Depends(get_db)):
    r = service.reject(db, user, service.get_request(db, user, req_id), body.comment.strip())
    db.commit()
    return _out(db, user, r)


@router.post("/requests/{req_id}/cancel", response_model=RequestOut)
def cancel(req_id: int, body: CancelIn, user: User = Depends(require("authenticated")),
           db: Session = Depends(get_db)):
    """Pracownik – własny wniosek przed rozpoczęciem; przełożony / kadry – także rozpoczęty (z powodem)."""
    r = service.cancel(db, user, service.get_request(db, user, req_id), body.comment)
    db.commit()
    return _out(db, user, r)


@router.get("/calendar", response_model=list[CalendarItem])
def calendar(date_from: date = Query(alias="from"), date_to: date = Query(alias="to"),
             user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    if date_to < date_from or (date_to - date_from).days > 92:
        raise HTTPException(422, "Zakres kalendarza: do 3 miesięcy")
    return service.calendar(db, user, date_from, date_to)


@router.get("/entitlements", response_model=list[EntitlementOut])
def entitlements(year: int = Query(ge=2000, le=2100), employee_id: int | None = None,
                 user: User = Depends(require("leave.record")), db: Session = Depends(get_db)):
    """Wymiar urlopu z opisem obliczenia (kadry)."""
    out = service.entitlements(db, user, year, employee_id)
    db.commit()
    return out


@router.post("/entitlements/calculate")
def recalculate(body: RecalculateIn, user: User = Depends(require("leave.record")), db: Session = Depends(get_db)):
    out = service.recalculate(db, user, body.year, body.employee_ids)
    db.commit()
    return out


@router.patch("/entitlements/{ent_id}", response_model=EntitlementOut)
def update_entitlement(ent_id: int, body: EntitlementPatch, user: User = Depends(require("leave.record")),
                       db: Session = Depends(get_db)):
    ent = service.update_entitlement(db, user, ent_id, body.adjustment_minutes, body.reason,
                                     body.carried_over_minutes, body.confirm)
    db.commit()
    return next(x for x in service.entitlements(db, user, ent.year, ent.employee_id) if x["id"] == ent.id)
