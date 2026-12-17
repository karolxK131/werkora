from datetime import date, time

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.audit import audit
from ..core.db import get_db
from ..core.security import require
from ..identity.models import User
from .models import Company, CompanySettings, Position, PublicHoliday, Team, WorkSchedule, WorkScheduleDay
from .schemas import (
    CompanyIn,
    CompanyOut,
    HolidayOut,
    NamedIn,
    PositionOut,
    ScheduleIn,
    ScheduleOut,
    SettingsIn,
    SettingsOut,
    TeamIn,
    TeamOut,
)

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


# ---------------- słowniki: zespoły, stanowiska, harmonogramy ----------------


def _own(db: Session, model, obj_id: int, user: User):
    obj = db.get(model, obj_id)
    if obj is None or obj.company_id != user.company_id:
        raise HTTPException(404, "Nie znaleziono")
    return obj


def _check_manager(db: Session, user: User, manager_user_id: int | None) -> None:
    if manager_user_id is not None:
        m = db.get(User, manager_user_id)
        if m is None or m.company_id != user.company_id or not m.active:
            raise HTTPException(422, "Nieznany kierownik")


def _check_unique_name(db: Session, model, user: User, name: str, label: str, exclude_id: int | None = None) -> None:
    """Nazwa unikalna w firmie bez względu na wielkość liter (np. „Brygada A” i „brygada a”)."""
    q = select(model.id).where(model.company_id == user.company_id, func.lower(model.name) == name.lower(),
                               model.archived_at.is_(None))
    if exclude_id is not None:
        q = q.where(model.id != exclude_id)
    if db.scalar(q.limit(1)):
        raise HTTPException(409, f"{label} „{name}” już istnieje")


def _archive(db: Session, user: User, model, obj_id: int, entity: str, used_column) -> None:
    """Usunięcie pozycji słownika = archiwizacja; niemożliwe, gdy jest użyta w bieżących warunkach pracowników."""
    from datetime import date as _date

    from ..employees.models import EmploymentTerms

    obj = _own(db, model, obj_id, user)
    used = db.scalar(select(func.count()).select_from(EmploymentTerms).where(
        EmploymentTerms.company_id == user.company_id, used_column == obj.id,
        (EmploymentTerms.valid_to.is_(None)) | (EmploymentTerms.valid_to >= _date.today())))
    if used:
        raise HTTPException(409, f"Pozycja „{obj.name}” jest używana w warunkach pracowników ({used}) – "
                                 "najpierw zmień ich warunki")
    from ..core.columns import now
    audit(db, user, "archive", entity, obj.id, name=obj.name)
    obj.archived_at = now()
    obj.name = f"{obj.name[:170]} (archiwum {obj.id})"  # zwalnia nazwę (unikalność w firmie)
    db.commit()


@router.get("/teams", response_model=list[TeamOut])
def list_teams(user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    return db.scalars(select(Team).where(Team.company_id == user.company_id, Team.archived_at.is_(None))
                      .order_by(Team.name)).all()


@router.post("/teams", response_model=TeamOut, status_code=201)
def create_team(body: TeamIn, user: User = Depends(require("employee.manage")), db: Session = Depends(get_db)):
    _check_manager(db, user, body.manager_user_id)
    _check_unique_name(db, Team, user, body.name, "Zespół")
    t = Team(company_id=user.company_id, **body.model_dump())
    db.add(t)
    db.flush()
    audit(db, user, "create", "team", t.id, **body.model_dump())
    db.commit()
    return t


@router.put("/teams/{team_id}", response_model=TeamOut)
def update_team(team_id: int, body: TeamIn, user: User = Depends(require("employee.manage")),
                db: Session = Depends(get_db)):
    t = _own(db, Team, team_id, user)
    _check_manager(db, user, body.manager_user_id)
    _check_unique_name(db, Team, user, body.name, "Zespół", t.id)
    audit(db, user, "update", "team", t.id, before={"name": t.name, "manager_user_id": t.manager_user_id},
          after=body.model_dump())
    t.name, t.manager_user_id = body.name, body.manager_user_id
    db.commit()
    return t


@router.get("/positions", response_model=list[PositionOut])
def list_positions(user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    return db.scalars(select(Position).where(Position.company_id == user.company_id, Position.archived_at.is_(None))
                      .order_by(Position.name)).all()


@router.post("/positions", response_model=PositionOut, status_code=201)
def create_position(body: NamedIn, user: User = Depends(require("employee.manage")), db: Session = Depends(get_db)):
    _check_unique_name(db, Position, user, body.name, "Stanowisko")
    p = Position(company_id=user.company_id, name=body.name)
    db.add(p)
    db.flush()
    audit(db, user, "create", "position", p.id, name=body.name)
    db.commit()
    return p


@router.put("/positions/{position_id}", response_model=PositionOut)
def update_position(position_id: int, body: NamedIn, user: User = Depends(require("employee.manage")),
                    db: Session = Depends(get_db)):
    p = _own(db, Position, position_id, user)
    _check_unique_name(db, Position, user, body.name, "Stanowisko", p.id)
    audit(db, user, "update", "position", p.id, before=p.name, after=body.name)
    p.name = body.name
    db.commit()
    return p


def _schedule_days(body: ScheduleIn) -> list[WorkScheduleDay]:
    idx = sorted(d.day_index for d in body.days)
    if idx != list(range(7)):
        raise HTTPException(422, "Harmonogram musi opisywać wszystkie 7 dni tygodnia (0 = poniedziałek)")
    if not any(d.is_working for d in body.days):
        raise HTTPException(422, "Harmonogram musi mieć co najmniej jeden dzień roboczy")
    for d in body.days:
        if not d.is_working:
            continue
        if d.start_time is None or d.end_time is None:
            raise HTTPException(422, "Dzień roboczy wymaga godzin od–do")
        if d.start_time == d.end_time:
            raise HTTPException(422, "Godzina zakończenia pracy jest taka sama jak rozpoczęcia")
        start, end = d.start_time.hour * 60 + d.start_time.minute, d.end_time.hour * 60 + d.end_time.minute
        span = end - start if end > start else end + 1440 - start
        if d.break_min >= span:
            raise HTTPException(422, "Przerwa jest dłuższa niż czas pracy w dniu")
        if body.daily_norm_min > span:
            raise HTTPException(422, f"Norma dobowa ({body.daily_norm_min} min) jest większa niż godziny pracy "
                                     f"w harmonogramie ({span} min)")
        if span - d.break_min > 2 * body.daily_norm_min:
            raise HTTPException(422, "Godziny pracy w harmonogramie są ponad dwukrotnie dłuższe niż norma dobowa")
    return [WorkScheduleDay(**d.model_dump()) if d.is_working else
            WorkScheduleDay(day_index=d.day_index, is_working=False, break_min=0) for d in body.days]


@router.get("/schedules", response_model=list[ScheduleOut])
def list_schedules(user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    return db.scalars(select(WorkSchedule).where(
        WorkSchedule.company_id == user.company_id, WorkSchedule.archived_at.is_(None))
        .order_by(WorkSchedule.name)).all()


@router.post("/schedules", response_model=ScheduleOut, status_code=201)
def create_schedule(body: ScheduleIn, user: User = Depends(require("employee.manage")), db: Session = Depends(get_db)):
    _check_unique_name(db, WorkSchedule, user, body.name, "Harmonogram")
    s = WorkSchedule(company_id=user.company_id, name=body.name, daily_norm_min=body.daily_norm_min,
                     days=_schedule_days(body))
    db.add(s)
    db.flush()
    audit(db, user, "create", "work_schedule", s.id, name=body.name)
    db.commit()
    return s


@router.put("/schedules/{schedule_id}", response_model=ScheduleOut)
def update_schedule(schedule_id: int, body: ScheduleIn, user: User = Depends(require("employee.manage")),
                    db: Session = Depends(get_db)):
    s = _own(db, WorkSchedule, schedule_id, user)
    _check_unique_name(db, WorkSchedule, user, body.name, "Harmonogram", s.id)
    before = ScheduleOut.model_validate(s).model_dump(mode="json")
    s.name, s.daily_norm_min = body.name, body.daily_norm_min
    s.days.clear()
    db.flush()
    s.days.extend(_schedule_days(body))
    audit(db, user, "update", "work_schedule", s.id, before=before)
    db.commit()
    return s


@router.delete("/teams/{team_id}", status_code=204)
def delete_team(team_id: int, user: User = Depends(require("employee.manage")), db: Session = Depends(get_db)):
    from ..employees.models import EmploymentTerms
    _archive(db, user, Team, team_id, "team", EmploymentTerms.team_id)


@router.delete("/positions/{position_id}", status_code=204)
def delete_position(position_id: int, user: User = Depends(require("employee.manage")),
                    db: Session = Depends(get_db)):
    from ..employees.models import EmploymentTerms
    _archive(db, user, Position, position_id, "position", EmploymentTerms.position_id)


@router.delete("/schedules/{schedule_id}", status_code=204)
def delete_schedule(schedule_id: int, user: User = Depends(require("employee.manage")),
                    db: Session = Depends(get_db)):
    from ..employees.models import EmploymentTerms
    _archive(db, user, WorkSchedule, schedule_id, "work_schedule", EmploymentTerms.schedule_id)
