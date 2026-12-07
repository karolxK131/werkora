from datetime import date, time

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.audit import audit
from ..core.db import get_db
from ..core.security import require
from ..identity.models import User
from .models import Company, CompanySettings, PublicHoliday
from .schemas import CompanyIn, CompanyOut, HolidayOut, SettingsIn, SettingsOut

router = APIRouter(prefix="/api/v1/org", tags=["organizacja"])

# Pora nocna (art. 151⁷ KP): 8 godzin w przedziale 21:00–7:00 → początek między 21:00 a 23:00.
NIGHT_START_MIN, NIGHT_START_MAX = time(21, 0), time(23, 0)


@router.get("/company", response_model=CompanyOut)
def get_company(user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    return db.get(Company, user.company_id)


@router.put("/company", response_model=CompanyOut)
def put_company(body: CompanyIn, user: User = Depends(require("settings.manage")), db: Session = Depends(get_db)):
    c = db.get(Company, user.company_id)
    before = {"name": c.name, "tax_id": c.tax_id, "address": c.address}
    for k, v in body.model_dump().items():
        setattr(c, k, v)
    audit(db, user, "update", "company", c.id, before=before, after=body.model_dump())
    db.commit()
    return c


@router.get("/settings", response_model=SettingsOut)
def get_settings(user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    return db.get(CompanySettings, user.company_id)


@router.patch("/settings", response_model=SettingsOut)
def patch_settings(body: SettingsIn, user: User = Depends(require("settings.manage")), db: Session = Depends(get_db)):
    s = db.get(CompanySettings, user.company_id)
    data = body.model_dump(exclude_unset=True, exclude_none=True)
    if "night_start" in data and not NIGHT_START_MIN <= data["night_start"] <= NIGHT_START_MAX:
        raise HTTPException(422, "Pora nocna to 8 godzin między 21:00 a 7:00 – początek od 21:00 do 23:00")
    changes = {k: [str(getattr(s, k)), str(v)] for k, v in data.items() if getattr(s, k) != v}
    for k, v in data.items():
        setattr(s, k, v)
    if changes:
        audit(db, user, "update", "company_settings", user.company_id, **changes)
    db.commit()
    return s


@router.get("/holidays", response_model=list[HolidayOut])
def holidays(year: int = Query(ge=2000, le=2100), user: User = Depends(require("authenticated")),
             db: Session = Depends(get_db)):
    return db.scalars(select(PublicHoliday).where(
        PublicHoliday.country == "PL", PublicHoliday.date >= date(year, 1, 1), PublicHoliday.date <= date(year, 12, 31))
        .order_by(PublicHoliday.date)).all()
