from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..core.security import require
from ..employees.service import today
from ..identity.models import User
from ..worktime.periods import parse_month
from . import service

router = APIRouter(prefix="/api/v1/dashboard", tags=["pulpit"])


@router.get("")
def dashboard(month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
              user: User = Depends(require("records.confirm")), db: Session = Depends(get_db)):
    """Pulpit: dziś (nieobecni, karty do zatwierdzenia, zadania po terminie, budżety) i wybrany miesiąc
    (godziny, nadgodziny, koszty – kwoty tylko dla szefa). Domyślnie bieżący miesiąc."""
    m = parse_month(month) if month else today().replace(day=1)
    return service.dashboard(db, user, m)
