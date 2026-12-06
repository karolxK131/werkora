from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..core.security import require
from ..identity.models import User
from ..worktime.service import own_employee
from . import service
from .schemas import BookableProject, MemberIn, ProjectDetail, ProjectIn, ProjectOut

router = APIRouter(prefix="/api/v1/projects", tags=["projekty"])
me = APIRouter(prefix="/api/v1/me/projects", tags=["projekty"])


@me.get("", response_model=list[BookableProject])
def my_projects(user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    """Projekty, na które mogę wpisywać czas w karcie."""
    return service.bookable_for(db, own_employee(db, user).id, user.company_id)


@router.get("", response_model=list[ProjectOut])
def list_projects(status: str | None = Query(default=None, pattern="^(planned|active|on_hold|completed|cancelled)$"),
                  user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    """Szef, administrator, księgowość – wszystkie; kierownik – prowadzone i własne; pracownik – własne."""
    projects = service.list_projects(db, user, status)
    minutes = service.minutes_by_project(db, user.company_id, [p.id for p in projects])
    return [service.project_out(db, user, p, minutes[p.id]) for p in projects]


@router.post("", response_model=ProjectDetail, status_code=201)
def create(body: ProjectIn, user: User = Depends(require("project.manage")), db: Session = Depends(get_db)):
    p = service.save(db, user, None, body.model_dump())
    db.commit()
    return service.detail(db, user, p)


@router.get("/{project_id}", response_model=ProjectDetail)
def get(project_id: int, user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    return service.detail(db, user, service.get_project(db, user, project_id))


@router.put("/{project_id}", response_model=ProjectDetail)
def update(project_id: int, body: ProjectIn, user: User = Depends(require("project.manage")),
           db: Session = Depends(get_db)):
    p = service.save(db, user, service.get_project(db, user, project_id), body.model_dump())
    db.commit()
    return service.detail(db, user, p)


@router.post("/{project_id}/members", response_model=ProjectDetail, status_code=201)
def add_member(project_id: int, body: MemberIn, user: User = Depends(require("project.manage")),
               db: Session = Depends(get_db)):
    p = service.get_project(db, user, project_id)
    service.add_member(db, user, p, body.employee_id)
    db.commit()
    db.refresh(p)
    return service.detail(db, user, p)


@router.delete("/{project_id}/members/{employee_id}", response_model=ProjectDetail)
def remove_member(project_id: int, employee_id: int, user: User = Depends(require("project.manage")),
                  db: Session = Depends(get_db)):
    p = service.get_project(db, user, project_id)
    service.remove_member(db, user, p, employee_id)
    db.commit()
    db.refresh(p)
    return service.detail(db, user, p)
