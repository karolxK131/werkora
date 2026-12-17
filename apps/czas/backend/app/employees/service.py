"""Kartoteki, warunki zatrudnienia z historią i zakres widoczności pracowników."""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..core.audit import audit
from ..core.permissions import ACCOUNTANT, ADMIN, MANAGER, OWNER
from ..identity.models import User
from ..org.models import Position, Team, WorkSchedule
from .models import Employee, EmploymentTerms

FULL_SCOPE_ROLES = (OWNER, ADMIN, ACCOUNTANT)


def today() -> date:
    return date.today()


# ---------------- zakres widoczności ----------------


def terms_on(db: Session, employee_id: int, day: date) -> EmploymentTerms | None:
    return db.scalar(select(EmploymentTerms).where(
        EmploymentTerms.employee_id == employee_id, EmploymentTerms.valid_from <= day,
        or_(EmploymentTerms.valid_to.is_(None), EmploymentTerms.valid_to >= day)))


def employee_scope(db: Session, user: User, day: date | None = None) -> set[int] | None:
    """Identyfikatory pracowników widocznych dla użytkownika w danym dniu; None = cała firma.

    Kierownik: pracownicy, dla których jest bezpośrednim przełożonym albo kierownikiem ich zespołu
    (wg warunków obowiązujących w danym dniu), oraz on sam. Pracownik: tylko on sam.
    """
    if user.role in FULL_SCOPE_ROLES:
        return None
    own = {user.employee_id} if user.employee_id else set()
    if user.role != MANAGER:
        return own
    day = day or today()
    managed_teams = select(Team.id).where(Team.company_id == user.company_id, Team.manager_user_id == user.id)
    rows = db.scalars(select(EmploymentTerms.employee_id).where(
        EmploymentTerms.company_id == user.company_id,
        EmploymentTerms.valid_from <= day,
        or_(EmploymentTerms.valid_to.is_(None), EmploymentTerms.valid_to >= day),
        or_(EmploymentTerms.manager_user_id == user.id, EmploymentTerms.team_id.in_(managed_teams))))
    return own | set(rows)


def get_employee(db: Session, user: User, employee_id: int) -> Employee:
    """Pracownik spoza zakresu = 404 (nie ujawniamy, że istnieje)."""
    e = db.get(Employee, employee_id)
    scope = employee_scope(db, user)
    if e is None or e.company_id != user.company_id or (scope is not None and e.id not in scope):
        raise HTTPException(404, "Nie znaleziono pracownika")
    return e


# ---------------- odczyt ----------------


def _names(db: Session, company_id: int) -> tuple[dict[int, str], dict[int, str]]:
    teams = dict(db.execute(select(Team.id, Team.name).where(Team.company_id == company_id)).all())
    positions = dict(db.execute(select(Position.id, Position.name).where(Position.company_id == company_id)).all())
    return teams, positions


def list_employees(db: Session, user: User, status: str | None = None, team_id: int | None = None,
                   q: str | None = None) -> list[dict]:
    day = today()
    stmt = select(Employee).where(Employee.company_id == user.company_id, Employee.archived_at.is_(None))
    scope = employee_scope(db, user)
    if scope is not None:
        stmt = stmt.where(Employee.id.in_(scope or {-1}))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Employee.first_name.ilike(like), Employee.last_name.ilike(like),
                              Employee.employee_no.ilike(like), Employee.email.ilike(like)))
    employees = list(db.scalars(stmt.order_by(Employee.last_name, Employee.first_name)))
    teams, positions = _names(db, user.company_id)
    users = dict(db.execute(select(User.employee_id, User.id).where(
        User.company_id == user.company_id, User.employee_id.is_not(None))).all())
    out = []
    for e in employees:
        t = terms_on(db, e.id, day) or (e.terms[-1] if e.terms else None)
        item = list_item(e, t, teams, positions, users.get(e.id), day)
        if status and item["status"] != status:
            continue
        if team_id and item["team_id"] != team_id:
            continue
        out.append(item)
    return out


def list_item(e: Employee, t: EmploymentTerms | None, teams: dict, positions: dict, user_id: int | None,
              day: date) -> dict:
    return {
        "id": e.id, "first_name": e.first_name, "last_name": e.last_name, "employee_no": e.employee_no,
        "email": e.email, "phone": e.phone, "status": e.status_on(day),
        "contract_type": t.contract_type if t else None, "fte": t.fte if t else None,
        "position": positions.get(t.position_id) if t and t.position_id else None,
        "team": teams.get(t.team_id) if t and t.team_id else None,
        "team_id": t.team_id if t else None, "manager_user_id": t.manager_user_id if t else None,
        "user_id": user_id,
    }


def employee_detail(db: Session, user: User, e: Employee) -> dict:
    day = today()
    teams, positions = _names(db, user.company_id)
    current = terms_on(db, e.id, day) or (e.terms[-1] if e.terms else None)
    uid = db.scalar(select(User.id).where(User.employee_id == e.id))
    d = list_item(e, current, teams, positions, uid, day)
    d.update({k: getattr(e, k) for k in (
        "address_street", "address_postal_code", "address_city", "cooperation_start", "cooperation_end",
        "prior_seniority_months", "education_seniority_months", "notes")})
    d["current_terms"] = current
    return d


def directory(db: Session, user: User) -> list[dict]:
    day = today()
    teams, positions = _names(db, user.company_id)
    out = []
    for e in db.scalars(select(Employee).where(Employee.company_id == user.company_id, Employee.archived_at.is_(None))
                        .order_by(Employee.last_name, Employee.first_name)):
        if e.status_on(day) != "active":
            continue
        t = terms_on(db, e.id, day)
        out.append({"id": e.id, "first_name": e.first_name, "last_name": e.last_name, "email": e.email,
                    "phone": e.phone, "position": positions.get(t.position_id) if t and t.position_id else None,
                    "team": teams.get(t.team_id) if t and t.team_id else None})
    return out


# ---------------- zapis ----------------


def _check_refs(db: Session, company_id: int, data: dict) -> None:
    for key, model, label in (("schedule_id", WorkSchedule, "harmonogram"), ("position_id", Position, "stanowisko"),
                              ("team_id", Team, "zespół")):
        if data.get(key) is not None:
            obj = db.get(model, data[key])
            if obj is None or obj.company_id != company_id:
                raise HTTPException(422, f"Nieznany {label}")
    if data.get("manager_user_id") is not None:
        m = db.get(User, data["manager_user_id"])
        if m is None or m.company_id != company_id or not m.active:
            raise HTTPException(422, "Nieznany przełożony")


def _terms_from(data: dict) -> dict:
    uop = data["contract_type"] == "UOP"
    data["requires_formal_record"] = True  # UOP: ewidencja; UZ: ewidencja liczby godzin (min. stawka godzinowa)
    data["leave_policy"] = "kodeks" if uop else ("umowna" if data.get("contractual_leave_days") else "brak")
    return data


def same_email(db: Session, company_id: int, email: str | None, exclude_id: int | None = None) -> list[dict]:
    """Inne kartoteki firmy z tym samym e-mailem (bez archiwalnych) – do ostrzeżenia w formularzu.
    Zapis nie jest blokowany: dwie osoby mogą świadomie dzielić skrzynkę, ale wtedy konto Werkora
    powiąże się tylko z jedną kartoteką."""
    email = (email or "").strip().lower()
    if not email:
        return []
    stmt = select(Employee).where(Employee.company_id == company_id, func.lower(Employee.email) == email,
                                  Employee.archived_at.is_(None))
    if exclude_id is not None:
        stmt = stmt.where(Employee.id != exclude_id)
    day = today()
    return [{"id": e.id, "name": e.full_name, "status": e.status_on(day)}
            for e in db.scalars(stmt.order_by(Employee.last_name, Employee.first_name, Employee.id))]


def _unlinked_user(db: Session, company_id: int, email: str | None) -> User | None:
    """Konto z tym e-mailem, które nie jest jeszcze powiązane z żadną kartoteką."""
    if not email:
        return None
    return db.scalar(select(User).where(User.company_id == company_id, func.lower(User.email) == email.strip().lower(),
                                        User.employee_id.is_(None)).limit(1))


def auto_link_employee(db: Session, e: Employee, actor: User | None = None) -> User | None:
    """Kartoteka z e-mailem pasującym do konta bez kartoteki → powiązanie (B8: kolejność zakładania obojętna)."""
    if not e.email or db.scalar(select(User.id).where(User.employee_id == e.id)):
        return None
    u = _unlinked_user(db, e.company_id, e.email)
    if u is None:
        return None
    u.employee_id = e.id
    db.flush()
    audit(db, actor or u, "link_account", "employee", e.id, user_id=u.id, auto=True)
    return u


def auto_link_user(db: Session, u: User) -> Employee | None:
    """Konto bez kartoteki (pierwsze logowanie) → kartoteka z tym samym e-mailem, jeśli nie ma jeszcze konta."""
    if u.employee_id is not None or not u.email:
        return None
    e = db.scalar(select(Employee).where(
        Employee.company_id == u.company_id, func.lower(Employee.email) == u.email.lower(),
        Employee.archived_at.is_(None),
        ~select(User.id).where(User.employee_id == Employee.id).exists()).order_by(Employee.id).limit(1))
    if e is None:
        return None
    u.employee_id = e.id
    db.flush()
    audit(db, u, "link_account", "employee", e.id, user_id=u.id, auto=True)
    return e


def link_account(db: Session, actor: User, e: Employee, email: str) -> User:
    """Ręczne powiązanie istniejącego konta (np. z Werkory) z kartoteką – naprawa B8/B3."""
    if db.scalar(select(User.id).where(User.employee_id == e.id)):
        raise HTTPException(409, "Pracownik ma już konto")
    u = db.scalar(select(User).where(User.company_id == e.company_id, func.lower(User.email) == email.strip().lower()))
    if u is None:
        raise HTTPException(404, "Nie ma konta z tym adresem e-mail w Czasie pracy – osoba musi najpierw wejść "
                                 "do modułu Czas pracy (konto zakłada się w Wycenach → Użytkownicy)")
    if u.employee_id is not None:
        raise HTTPException(409, "To konto jest już powiązane z inną kartoteką")
    u.employee_id = e.id
    db.flush()
    audit(db, actor, "link_account", "employee", e.id, user_id=u.id)
    return u


def create_employee(db: Session, actor: User, payload) -> Employee:
    from ..worktime import periods

    periods.check_open_from(db, actor.company_id, payload.cooperation_start, "Dodanie pracownika z tą datą")
    data = payload.model_dump(exclude={"terms"})
    terms = _terms_from(payload.terms.model_dump())
    if terms["schedule_id"] is None and terms["contract_type"] == "UOP":
        # domyślnie pierwszy harmonogram firmy (po instalacji: pn–pt 7:00–15:00)
        terms["schedule_id"] = db.scalar(select(WorkSchedule.id).where(
            WorkSchedule.company_id == actor.company_id, WorkSchedule.archived_at.is_(None))
            .order_by(WorkSchedule.id).limit(1))
    _check_refs(db, actor.company_id, terms)
    e = Employee(company_id=actor.company_id, **data)
    db.add(e)
    db.flush()
    db.add(EmploymentTerms(company_id=actor.company_id, employee_id=e.id, created_by=actor.id, **terms))
    db.flush()
    audit(db, actor, "create", "employee", e.id, contract_type=terms["contract_type"])
    auto_link_employee(db, e, actor)
    return e


def update_employee(db: Session, actor: User, e: Employee, payload) -> Employee:
    data = payload.model_dump(exclude_unset=True)
    changes = {k: [str(getattr(e, k)), str(v)] for k, v in data.items() if getattr(e, k) != v}
    for k, v in data.items():
        setattr(e, k, v)
    if changes:
        audit(db, actor, "update", "employee", e.id, **changes)
    if "email" in changes:
        auto_link_employee(db, e, actor)
    return e


def add_terms(db: Session, actor: User, e: Employee, payload) -> EmploymentTerms:
    """Nowe warunki od daty: zamyka poprzedni okres dzień wcześniej. Historii nie nadpisujemy."""
    from ..worktime import periods

    data = _terms_from(payload.model_dump())
    _check_refs(db, actor.company_id, data)
    start = data["valid_from"]
    periods.check_open_from(db, actor.company_id, start, "Zmiana warunków zatrudnienia")
    if start < e.cooperation_start:
        raise HTTPException(422, "Warunki nie mogą obowiązywać przed rozpoczęciem współpracy")
    if e.cooperation_end and start > e.cooperation_end:
        raise HTTPException(422, "Współpraca zakończyła się przed tą datą")
    if any(t.valid_from >= start for t in e.terms):
        raise HTTPException(409, "Istnieją warunki od tej lub późniejszej daty – najpierw anuluj zaplanowaną zmianę")
    prev = e.terms[-1] if e.terms else None
    if prev is not None and (prev.valid_to is None or prev.valid_to >= start):
        prev.valid_to = start - timedelta(days=1)
    db.flush()
    t = EmploymentTerms(company_id=actor.company_id, employee_id=e.id, created_by=actor.id,
                        valid_to=e.cooperation_end, **data)
    db.add(t)
    db.flush()
    audit(db, actor, "add_terms", "employee", e.id, terms_id=t.id, valid_from=str(start),
          reason=data.get("change_reason"))
    return t


def cancel_terms(db: Session, actor: User, e: Employee, terms_id: int) -> None:
    """Anulowanie zaplanowanej (przyszłej) zmiany – poprzedni okres znowu trwa dalej."""
    t = next((t for t in e.terms if t.id == terms_id), None)
    if t is None:
        raise HTTPException(404, "Nie znaleziono warunków")
    if t.valid_from <= today():
        raise HTTPException(409, "Warunki już obowiązują – wprowadź nową zmianę zamiast anulować")
    if t is not e.terms[-1]:
        raise HTTPException(409, "Można anulować tylko ostatnią zaplanowaną zmianę")
    idx = e.terms.index(t)
    if idx == 0:
        raise HTTPException(409, "Nie można anulować pierwszych warunków współpracy")
    e.terms.remove(t)
    db.flush()
    e.terms[idx - 1].valid_to = e.cooperation_end
    audit(db, actor, "cancel_terms", "employee", e.id, valid_from=str(t.valid_from))


def end_cooperation(db: Session, actor: User, e: Employee, end_date: date, reason: str) -> None:
    from ..pay.models import PayTerms

    if end_date < e.cooperation_start:
        raise HTTPException(422, "Data zakończenia przed rozpoczęciem współpracy")
    if any(t.valid_from > end_date for t in e.terms):
        raise HTTPException(409, "Istnieją warunki zaczynające się po dacie zakończenia – najpierw je anuluj")
    if e.cooperation_end is not None and end_date > e.cooperation_end:
        raise HTTPException(409, f"Współpraca zakończyła się już {e.cooperation_end:%d.%m.%Y} – nie można jej "
                                 "przedłużyć tą akcją (dodaj nowe warunki zatrudnienia)")
    from ..worktime.models import Timesheet, TimesheetDay

    later = db.execute(select(func.count(func.distinct(Timesheet.id)),
                              func.coalesce(func.sum(TimesheetDay.worked_minutes), 0))
                       .select_from(TimesheetDay).join(Timesheet, Timesheet.id == TimesheetDay.timesheet_id)
        .where(TimesheetDay.employee_id == e.id, TimesheetDay.work_date > end_date,
               TimesheetDay.worked_minutes > 0, Timesheet.status.in_(("submitted", "approved", "locked")))).one()
    if later[0]:
        raise HTTPException(409, f"Pracownik ma wysłane lub zatwierdzone godziny po {end_date:%d.%m.%Y} "
                                 f"({later[0]} kart, {later[1] // 60}:{later[1] % 60:02d} h) – zakończenie współpracy "
                                 "ukryłoby je w kosztach. Najpierw zwróć karty do poprawy albo wybierz "
                                 "późniejszą datę.")
    previous_end = e.cooperation_end
    e.cooperation_end = end_date
    for t in e.terms:
        if t.valid_to is None or t.valid_to > end_date:
            t.valid_to = end_date
    for p in db.scalars(select(PayTerms).where(PayTerms.employee_id == e.id, PayTerms.status == "active")):
        if p.valid_from > end_date:
            p.status = "cancelled"
        elif p.valid_to is None or p.valid_to > end_date:
            p.valid_to = end_date
    if end_date < today():
        u = db.scalar(select(User).where(User.employee_id == e.id))
        if u is not None and u.role != OWNER:
            u.active = False
    audit(db, actor, "end_cooperation", "employee", e.id, end_date=str(end_date), reason=reason,
          previous_end=str(previous_end) if previous_end else None)


def create_account(db: Session, actor: User, e: Employee, email: str, role: str) -> tuple[User, str]:
    from ..identity import platform
    from ..identity import service as identity

    if db.scalar(select(User.id).where(User.employee_id == e.id)):
        raise HTTPException(409, "Pracownik ma już konto")
    if platform.enabled():
        # Werkora: konta zakłada się w Wycenach (Użytkownicy) – lokalne konto z hasłem byłoby martwe (B9)
        raise HTTPException(409, "W Werkorze konto zakłada się w Wycenach (Ustawienia → Użytkownicy), potem "
                                 "w kartotece wybierz „Powiąż z kontem”")
    if _unlinked_user(db, e.company_id, email) is not None:
        raise HTTPException(409, "Konto z tym adresem już istnieje – użyj „Powiąż z istniejącym kontem”")
    u, pw = identity.create_user(db, actor, email, e.full_name, role)
    u.employee_id = e.id
    audit(db, actor, "link_account", "employee", e.id, user_id=u.id)
    return u, pw


def history(db: Session, e: Employee, include_pay: bool) -> list[dict]:
    from ..core.audit import AuditLog

    entities = ["employee"] + (["pay_terms"] if include_pay else [])
    rows = db.execute(select(AuditLog, User.name).outerjoin(User, User.id == AuditLog.user_id).where(
        AuditLog.company_id == e.company_id, AuditLog.entity.in_(entities), AuditLog.entity_id == e.id,
        AuditLog.action != "view_pay")
        .order_by(AuditLog.ts.desc()).limit(200)).all()
    return [{"ts": a.ts.isoformat(), "action": a.action, "entity": a.entity, "user": name, "detail": a.detail}
            for a, name in rows]
