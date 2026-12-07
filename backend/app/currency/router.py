from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..core.security import require
from .models import Currency

router = APIRouter(prefix="/api/v1/currency", tags=["waluty"])


class CurrencyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    code: str
    name: str
    minor_units: int
    nbp_table: str | None
    active: bool


@router.get("/currencies", response_model=list[CurrencyOut])
def currencies(active_only: bool = True, _=Depends(require("authenticated")), db: Session = Depends(get_db)):
    q = select(Currency).order_by(Currency.code)
    if active_only:
        q = q.where(Currency.active.is_(True))
    return db.scalars(q).all()
