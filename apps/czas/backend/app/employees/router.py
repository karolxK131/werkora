from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..core.permissions import allowed
from ..core.security import require
from ..identity.models import User
from ..identity.schemas import UserCreatedOut, UserOut
from . import service
from .schemas import (
    AccountIn,
    DirectoryItem,
    EmployeeCreateIn,
    EmployeeListItem,
    EmployeeOut,
    EmployeeUpdateIn,
    EndCooperationIn,
    HistoryItem,
    LinkAccountIn,
    TermsIn,
    TermsOut,
)

router = APIRouter(prefix="/api/v1/employees", tags=["pracownicy"])


@router.get("", response_model=list[EmployeeListItem])
def list_employees(status: str | None = Query(default=None, pattern="^(active|planned|ended)$"),
                   team_id: int | None = None, q: str | None = Query(default=None, max_length=100),
                   user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    """Lista w zakresie użytkownika: firma / zespół kierownika / tylko własna kartoteka."""
    return service.list_employees(db, user, status, team_id, q)


@router.get("/directory", response_model=list[DirectoryItem])
def directory(user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    return service.directory(db, user)


@router.get("/email-check")
def email_check(email: str = Query(max_length=254), exclude_id: int | None = None,
                user: User = Depends(require("employee.manage")), db: Session = Depends(get_db)):
    """Kartoteki z tym samym e-mailem – formularz pokazuje ostrzeżenie (nie blokuje zapisu)."""
    return {"duplicates": service.same_email(db, user.company_id, email, exclude_id)}


@router.post("", response_model=EmployeeOut, status_code=201)
def create_employee(body: EmployeeCreateIn, user: User = Depends(require("employee.manage")),
                    db: Session = Depends(get_db)):
    e = service.create_employee(db, user, body)
    db.commit()
    return service.employee_detail(db, user, e)


@router.get("/{employee_id}", response_model=EmployeeOut)
def get_employee(employee_id: int, user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    return service.employee_detail(db, user, service.get_employee(db, user, employee_id))


@router.patch("/{employee_id}", response_model=EmployeeOut)
def update_employee(employee_id: int, body: EmployeeUpdateIn, user: User = Depends(require("employee.manage")),
                    db: Session = Depends(get_db)):
    e = service.get_employee(db, user, employee_id)
    service.update_employee(db, user, e, body)
    db.commit()
    return service.employee_detail(db, user, e)


@router.get("/{employee_id}/terms", response_model=list[TermsOut])
def list_terms(employee_id: int, user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    return service.get_employee(db, user, employee_id).terms


@router.post("/{employee_id}/terms", response_model=TermsOut, status_code=201)
def add_terms(employee_id: int, body: TermsIn, user: User = Depends(require("employee.manage")),
              db: Session = Depends(get_db)):
    t = service.add_terms(db, user, service.get_employee(db, user, employee_id), body)
    db.commit()
    return t


@router.delete("/{employee_id}/terms/{terms_id}", status_code=204)
def cancel_terms(employee_id: int, terms_id: int, user: User = Depends(require("employee.manage")),
                 db: Session = Depends(get_db)):
    service.cancel_terms(db, user, service.get_employee(db, user, employee_id), terms_id)
    db.commit()


@router.post("/{employee_id}/end-cooperation", response_model=EmployeeOut)
def end_cooperation(employee_id: int, body: EndCooperationIn, user: User = Depends(require("employee.manage")),
                    db: Session = Depends(get_db)):
    e = service.get_employee(db, user, employee_id)
    service.end_cooperation(db, user, e, body.end_date, body.reason)
    db.commit()
    return service.employee_detail(db, user, e)


@router.post("/{employee_id}/account", response_model=UserCreatedOut, status_code=201)
def create_account(employee_id: int, body: AccountIn, user: User = Depends(require("user.manage")),
                   db: Session = Depends(get_db)):
    u, pw = service.create_account(db, user, service.get_employee(db, user, employee_id), body.email, body.role)
    db.commit()
    return UserCreatedOut(user=UserOut.model_validate(u), initial_password=pw)


@router.post("/{employee_id}/link-account", response_model=EmployeeOut)
def link_account(employee_id: int, body: LinkAccountIn, user: User = Depends(require("user.manage")),
                 db: Session = Depends(get_db)):
    """Powiązanie istniejącego konta (po e-mailu) z kartoteką – gdy konto powstało przed kartoteką."""
    e = service.get_employee(db, user, employee_id)
    service.link_account(db, user, e, body.email)
    db.commit()
    return service.employee_detail(db, user, e)


@router.get("/{employee_id}/history", response_model=list[HistoryItem])
def history(employee_id: int, user: User = Depends(require("employee.manage")), db: Session = Depends(get_db)):
    e = service.get_employee(db, user, employee_id)
    return service.history(db, e, include_pay=allowed(user.role, "pay.view"))
