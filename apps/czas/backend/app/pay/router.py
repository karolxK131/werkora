from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..core.audit import audit
from ..core.db import get_db
from ..core.security import require
from ..employees.service import get_employee
from ..identity.models import User
from . import service
from .schemas import PayTermsIn, PayTermsOut

# D-06: stawki widzi i zmienia wyłącznie szef (OWNER).
router = APIRouter(prefix="/api/v1/employees/{employee_id}/pay-terms", tags=["wynagrodzenia"])


@router.get("", response_model=list[PayTermsOut])
def list_pay(employee_id: int, user: User = Depends(require("pay.view")), db: Session = Depends(get_db)):
    e = get_employee(db, user, employee_id)
    audit(db, user, "view_pay", "pay_terms", e.id)  # dziennik odczytów danych płacowych (RODO)
    db.commit()
    return service.list_pay(db, e)


@router.post("", response_model=PayTermsOut, status_code=201)
def add_pay(employee_id: int, body: PayTermsIn, user: User = Depends(require("pay.manage")),
            db: Session = Depends(get_db)):
    row = service.add_pay(db, user, get_employee(db, user, employee_id), body)
    db.commit()
    return row


@router.delete("/{pay_id}", status_code=204)
def cancel_pay(employee_id: int, pay_id: int, reason: str | None = Query(default=None, max_length=300),
               user: User = Depends(require("pay.manage")), db: Session = Depends(get_db)):
    service.cancel_pay(db, user, get_employee(db, user, employee_id), pay_id, reason)
    db.commit()
