"""Trasy etapu 4c: miesiąc (stan, blokada), miesięczna ewidencja i eksporty, przypomnienia."""

from __future__ import annotations

import unicodedata
from datetime import date, datetime

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..core.audit import audit
from ..core.db import get_db
from ..core.security import require
from ..employees.models import Employee
from ..identity.models import User
from ..org.models import Company
from . import export, payroll, periods, reminders
from .service import own_employee

router = APIRouter(prefix="/api/v1", tags=["miesiąc i ewidencja"])
MonthPath = str
FormatQ = Query(default="pdf", pattern="^(pdf|xlsx)$")
MEDIA = {"pdf": "application/pdf", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
         "csv": "text/csv; charset=utf-8"}
PayrollFormatQ = Query(default="xlsx", pattern="^(xlsx|csv)$")


class UnlockIn(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)


class ReminderOut(BaseModel):
    kind: str
    level: str
    message: str
    link: str | None = None


class RecordItem(BaseModel):
    id: int
    employee_id: int
    employee_name: str
    period_month: date
    revision: int
    status: str
    contract_type: str
    norm_minutes: int | None
    worked_minutes: int
    night_minutes: int
    sunday_minutes: int
    holiday_minutes: int
    overtime_50_minutes: int
    overtime_100_minutes: int
    overtime_minutes: int
    absence_minutes: int
    warnings_count: int
    confirmed_at: datetime | None


class RecordDetail(RecordItem):
    working_time_system: str | None
    fte: float | None
    totals: dict
    days: list[dict]
    warnings: list[dict]
    rules_version: str
    generated_at: datetime
    generated_by: str | None
    confirmed_by: str | None
    overtime_daily_minutes: int
    overtime_weekly_minutes: int


def _file(content: bytes, fmt: str, name: str) -> Response:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().replace(" ", "_")
    return Response(content, media_type=MEDIA[fmt],
                    headers={"Content-Disposition": f'attachment; filename="{ascii_name}.{fmt}"'})


def _export(db: Session, rec_id: int, user: User, fmt: str, own: bool = False) -> Response:
    r = periods.get_record(db, user, rec_id, own_only=own)
    d = periods.record_detail(db, r)
    company = db.get(Company, user.company_id).name
    data = export.pdf(d, company) if fmt == "pdf" else export.xlsx(d, company)
    return _file(data, fmt, f"ewidencja_{periods.month_key(r.period_month)}_{d['employee_name']}")


# ---------------- miesiąc ----------------


@router.get("/periods/{month}")
def month_status(month: MonthPath, user: User = Depends(require("records.confirm")), db: Session = Depends(get_db)):
    """Stan miesiąca: karty wg statusu, co blokuje zamknięcie, ewidencje pracowników."""
    return periods.status(db, user, periods.parse_month(month))


@router.post("/periods/{month}/lock")
def lock(month: MonthPath, user: User = Depends(require("period.lock")), db: Session = Depends(get_db)):
    out = periods.lock(db, user, periods.parse_month(month))
    db.commit()
    return out


@router.post("/periods/{month}/unlock")
def unlock(month: MonthPath, body: UnlockIn, user: User = Depends(require("period.lock")),
           db: Session = Depends(get_db)):
    out = periods.unlock(db, user, periods.parse_month(month), body.reason)
    db.commit()
    return out


@router.post("/periods/{month}/confirm-records")
def confirm_all(month: MonthPath, user: User = Depends(require("records.confirm")), db: Session = Depends(get_db)):
    n = periods.confirm_all(db, user, periods.parse_month(month))
    db.commit()
    return {"confirmed": n}


@router.get("/periods/{month}/export")
def month_export(month: MonthPath, user: User = Depends(require("records.confirm")), db: Session = Depends(get_db)):
    """Zestawienie miesiąca (XLSX) – wszyscy pracownicy, bez stawek i kwot."""
    m = periods.parse_month(month)
    items = [periods.record_item(r, e) for r, e in periods.current_records(db, user.company_id, m)]
    company = db.get(Company, user.company_id).name
    return _file(export.month_xlsx(items, periods.month_key(m), company), "xlsx",
                 f"ewidencja_{periods.month_key(m)}_zestawienie")


@router.get("/periods/{month}/payroll-export")
def payroll_export(month: MonthPath, format: str = PayrollFormatQ, user: User = Depends(require("records.confirm")),
                   db: Session = Depends(get_db)):
    """Zestawienie do płac (XLSX/CSV): godziny, nadgodziny, nieobecności wg rodzaju; stawki tylko dla szefa."""
    m = periods.parse_month(month)
    data = payroll.build(db, user, m)
    company = db.get(Company, user.company_id).name
    content = payroll.xlsx(data, company) if format == "xlsx" else payroll.csv_bytes(data)
    audit(db, user, "payroll.export", "period", None, month=data["month"], format=format,
          with_pay=data["with_pay"], employees=data["employees"])
    db.commit()
    return _file(content, format, f"place_{data['month']}")


# ---------------- ewidencja ----------------


@router.get("/time-records/{record_id}", response_model=RecordDetail)
def record(record_id: int, user: User = Depends(require("records.confirm")), db: Session = Depends(get_db)):
    return periods.record_detail(db, periods.get_record(db, user, record_id))


@router.post("/time-records/{record_id}/confirm", response_model=RecordDetail)
def confirm(record_id: int, user: User = Depends(require("records.confirm")), db: Session = Depends(get_db)):
    r = periods.confirm(db, user, periods.get_record(db, user, record_id))
    db.commit()
    return periods.record_detail(db, r)


@router.get("/time-records/{record_id}/export")
def record_export(record_id: int, format: str = FormatQ, user: User = Depends(require("records.confirm")),
                  db: Session = Depends(get_db)):
    return _export(db, record_id, user, format)


# ---------------- pracownik ----------------


@router.get("/me/time-records", response_model=list[RecordItem])
def my_records(user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    """Własne potwierdzone ewidencje."""
    e: Employee = own_employee(db, user)
    return periods.own_records(db, e)


@router.get("/me/time-records/{record_id}/export")
def my_record_export(record_id: int, format: str = FormatQ, user: User = Depends(require("authenticated")),
                     db: Session = Depends(get_db)):
    return _export(db, record_id, user, format, own=True)


@router.get("/me/reminders", response_model=list[ReminderOut])
def my_reminders(user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    return reminders.reminders(db, user)
