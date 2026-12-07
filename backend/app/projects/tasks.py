"""Zadania w projektach (etap 6a): lista, moje zadania, komentarze, historia zmian (audit_log).

Założenia (docs/ZALOZENIA_EWIDENCJI.md, Z1–Z5):
- Z1: zadanie zawsze należy do projektu; widzi je każdy, kto widzi projekt.
- Z2: zadania tworzy, edytuje i usuwa ten, kto może zarządzać projektem (szef, administrator, kierownik projektu).
- Z3: wykonawcą może być tylko członek zespołu projektu (jedna osoba albo nikt).
- Z4: wykonawca zmienia sam status swojego zadania (do zrobienia, w toku, do sprawdzenia, zrobione), anulować nie może.
- Z5: komentować może każdy, kto widzi projekt; komentarz poprawia lub usuwa autor, usuwa też zarządzający projektem.

Po MVP (etap 6b, założenia KB1–KB4):
- KB1: tablica Kanban ma kolumny statusów; kolejność w kolumnie (position) ustala przeciąganie.
- KB2: przeciągać może ten, kto może zmienić status (Z4); zmiana kolumny = zmiana statusu (w historii),
  sama zmiana kolejności nie trafia do historii.
- KB3: zadanie, które trafia do kolumny inaczej niż przeciągnięciem (nowe, zmiana statusu), ląduje na jej końcu.
- KB5: załączniki dodaje każdy, kto widzi projekt (jak komentarze); usuwa autor albo zarządzający projektem.
  Usunięcie zadania usuwa jego załączniki z serwera.
- KB4: kalendarz pokazuje zadania z terminem w wybranym zakresie (bez anulowanych) ze wszystkich projektów,
  które użytkownik widzi; zakres najwyżej 100 dni.
"""

from __future__ import annotations

from datetime import date

from fastapi import HTTPException
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from ..core.audit import AuditLog, audit
from ..core.columns import now
from ..employees.models import Employee
from ..employees.service import today
from ..files import storage
from ..files.models import StoredFile
from ..identity.models import User
from .models import OPEN_TASK_STATUSES, Project, ProjectMember, Task, TaskAttachment, TaskComment
from .service import _visible_stmt, can_manage, get_project

ASSIGNEE_STATUSES = ("todo", "in_progress", "review", "done")
FIELDS = ("title", "description", "due_date", "priority", "status", "assignee_employee_id")
_PRIORITY_ORDER = case({"urgent": 0, "high": 1, "normal": 2, "low": 3}, value=Task.priority)
_STATUS_ORDER = case({"in_progress": 0, "review": 1, "todo": 2, "done": 3, "cancelled": 4}, value=Task.status)


def _order(stmt):
    return stmt.order_by(_STATUS_ORDER, Task.due_date.asc().nulls_last(), _PRIORITY_ORDER, Task.id)


def _names(db: Session, model, ids) -> dict[int, str]:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    if model is Employee:
        return {i: f"{f} {last}" for i, f, last in db.execute(
            select(Employee.id, Employee.first_name, Employee.last_name).where(Employee.id.in_(ids)))}
    return dict(db.execute(select(User.id, User.name).where(User.id.in_(ids))).all())


def is_assignee(user: User, t: Task) -> bool:
    return bool(user.employee_id) and t.assignee_employee_id == user.employee_id


def many_out(db: Session, user: User, tasks: list[Task], projects: dict[int, Project] | None = None) -> list[dict]:
    if not tasks:
        return []
    ids = [t.id for t in tasks]
    counts = dict(db.execute(select(TaskComment.task_id, func.count()).where(TaskComment.task_id.in_(ids))
                             .group_by(TaskComment.task_id)).all())
    projects = projects or {p.id: p for p in db.scalars(select(Project).where(
        Project.id.in_({t.project_id for t in tasks})))}
    emp = _names(db, Employee, [t.assignee_employee_id for t in tasks])
    users = _names(db, User, [t.created_by for t in tasks])
    d = today()
    out = []
    for t in tasks:
        p = projects[t.project_id]
        manage = can_manage(user, p)
        out.append({
            "id": t.id, "project_id": p.id, "project_name": p.name, "project_number": p.number,
            "title": t.title, "description": t.description, "due_date": t.due_date, "priority": t.priority,
            "status": t.status, "position": t.position, "assignee_employee_id": t.assignee_employee_id,
            "assignee_name": emp.get(t.assignee_employee_id), "created_by_name": users.get(t.created_by),
            "created_at": t.created_at, "completed_at": t.completed_at, "comments_count": counts.get(t.id, 0),
            "overdue": bool(t.due_date and t.due_date < d and t.status in OPEN_TASK_STATUSES),
            "can_edit": manage, "can_change_status": manage or is_assignee(user, t)})
    return out


def task_out(db: Session, user: User, t: Task) -> dict:
    return many_out(db, user, [t])[0]


def get_task(db: Session, user: User, task_id: int) -> tuple[Task, Project]:
    t = db.get(Task, task_id)
    if t is None or t.company_id != user.company_id:
        raise HTTPException(404, "Nie znaleziono zadania")
    try:
        p = get_project(db, user, t.project_id)
    except HTTPException:
        raise HTTPException(404, "Nie znaleziono zadania") from None
    return t, p


def list_for_project(db: Session, user: User, p: Project, status: str | None, assignee: int | None) -> list[dict]:
    stmt = select(Task).where(Task.project_id == p.id)
    if status == "open":
        stmt = stmt.where(Task.status.in_(OPEN_TASK_STATUSES))
    elif status:
        stmt = stmt.where(Task.status == status)
    if assignee is not None:
        stmt = stmt.where(Task.assignee_employee_id == assignee)
    return many_out(db, user, list(db.scalars(_order(stmt))), {p.id: p})


def my_tasks(db: Session, user: User, include_done: bool) -> list[dict]:
    if not user.employee_id:
        return []
    stmt = (select(Task).join(Project, Project.id == Task.project_id)
            .where(Task.company_id == user.company_id, Task.assignee_employee_id == user.employee_id,
                   Project.archived_at.is_(None)))
    if not include_done:
        stmt = stmt.where(Task.status.in_(OPEN_TASK_STATUSES))
    return many_out(db, user, list(db.scalars(_order(stmt))))


def overdue_count(db: Session, user: User) -> int:
    if not user.employee_id:
        return 0
    return db.scalar(select(func.count()).select_from(Task).join(Project, Project.id == Task.project_id).where(
        Task.company_id == user.company_id, Task.assignee_employee_id == user.employee_id,
        Task.status.in_(OPEN_TASK_STATUSES), Task.due_date < today(), Project.archived_at.is_(None))) or 0


def _check_assignee(db: Session, p: Project, employee_id: int | None) -> None:
    if employee_id is None:
        return
    if not db.scalar(select(ProjectMember.id).where(ProjectMember.project_id == p.id,
                                                    ProjectMember.employee_id == employee_id)):
        raise HTTPException(422, "Wykonawca musi należeć do zespołu projektu")


def _set_status(t: Task, status: str, db: Session | None = None) -> None:
    if status == "done" and t.status != "done":
        t.completed_at = now()
    elif status != "done":
        t.completed_at = None
    if db is not None and status != t.status:          # KB3: nowa kolumna → na koniec
        t.position = (db.scalar(select(func.max(Task.position)).where(
            Task.project_id == t.project_id, Task.status == status, Task.id != t.id)) or -1) + 1
    t.status = status


def create(db: Session, user: User, p: Project, data: dict) -> Task:
    if not can_manage(user, p):
        raise HTTPException(403, "Zadania dodaje kierownik projektu, administrator albo szef")
    _check_assignee(db, p, data.get("assignee_employee_id"))
    status = data.pop("status")
    t = Task(company_id=p.company_id, project_id=p.id, created_by=user.id, status=None, **data)
    _set_status(t, status, db)
    db.add(t)
    db.flush()
    audit(db, user, "create", "task", t.id, project_id=p.id, title=t.title)
    return t


def update(db: Session, user: User, t: Task, p: Project, data: dict) -> None:
    if not can_manage(user, p):
        raise HTTPException(403, "Brak uprawnień do edycji zadania")
    if data["assignee_employee_id"] != t.assignee_employee_id:
        _check_assignee(db, p, data["assignee_employee_id"])
    changes = {k: [_s(getattr(t, k)), _s(v)] for k, v in data.items() if getattr(t, k) != v}
    for k, v in data.items():
        if k == "status":
            _set_status(t, v, db)
        else:
            setattr(t, k, v)
    if changes:
        audit(db, user, "update", "task", t.id, **changes)


def _check_status_right(user: User, t: Task, p: Project, status: str) -> None:
    if not can_manage(user, p):
        if not is_assignee(user, t):
            raise HTTPException(403, "Status zmienia wykonawca albo kierownik projektu")
        if status not in ASSIGNEE_STATUSES:
            raise HTTPException(403, "Zadanie anuluje kierownik projektu")


def change_status(db: Session, user: User, t: Task, p: Project, status: str) -> None:
    _check_status_right(user, t, p, status)
    if status != t.status:
        audit(db, user, "update", "task", t.id, status=[t.status, status])
        _set_status(t, status, db)


def move(db: Session, user: User, t: Task, p: Project, status: str, position: int) -> None:
    """Kanban (KB1–KB2): przenosi zadanie do kolumny `status` na miejsce `position` (od 0) i numeruje kolumnę."""
    _check_status_right(user, t, p, status)
    if status != t.status:
        audit(db, user, "update", "task", t.id, status=[t.status, status])
        _set_status(t, status)
    column = [x for x in db.scalars(select(Task).where(Task.project_id == p.id, Task.status == status,
                                                     Task.id != t.id).order_by(Task.position, Task.id))]
    column.insert(max(0, min(position, len(column))), t)
    for i, x in enumerate(column):
        x.position = i


MAX_CALENDAR_DAYS = 100


def calendar(db: Session, user: User, date_from: date, date_to: date, project_id: int | None,
             mine: bool) -> list[dict]:
    """KB4: zadania z terminem w zakresie, z projektów widocznych dla użytkownika."""
    if date_to < date_from:
        raise HTTPException(422, "Koniec zakresu przed początkiem")
    if (date_to - date_from).days > MAX_CALENDAR_DAYS:
        raise HTTPException(422, f"Zakres kalendarza najwyżej {MAX_CALENDAR_DAYS} dni")
    visible = _visible_stmt(user).with_only_columns(Project.id)
    stmt = select(Task).where(Task.company_id == user.company_id, Task.project_id.in_(visible),
                              Task.status != "cancelled", Task.due_date.between(date_from, date_to))
    if project_id is not None:
        stmt = stmt.where(Task.project_id == project_id)
    if mine:
        stmt = stmt.where(Task.assignee_employee_id == (user.employee_id or -1))
    return many_out(db, user, list(db.scalars(stmt.order_by(Task.due_date, _PRIORITY_ORDER, Task.id))))


def delete(db: Session, user: User, t: Task, p: Project) -> list[str]:
    """Usuwa zadanie i jego załączniki (KB5). Zwraca klucze plików do skasowania po commit."""
    if not can_manage(user, p):
        raise HTTPException(403, "Brak uprawnień do usunięcia zadania")
    audit(db, user, "delete", "task", t.id, project_id=p.id, title=t.title)
    files = list(db.scalars(select(StoredFile).join(TaskAttachment, TaskAttachment.file_id == StoredFile.id)
                            .where(TaskAttachment.task_id == t.id)))
    db.delete(t)
    db.flush()
    for f in files:
        db.delete(f)
    return [f.storage_key for f in files]


def _s(v) -> str | None:
    return None if v is None else str(v)


# --- komentarze i historia ---------------------------------------------------------------------------------------


def comments(db: Session, user: User, t: Task, p: Project) -> list[dict]:
    rows = list(db.scalars(select(TaskComment).where(TaskComment.task_id == t.id).order_by(TaskComment.id)))
    names = _names(db, User, [c.author_user_id for c in rows])
    manage = can_manage(user, p)
    return [{"id": c.id, "author_user_id": c.author_user_id, "author_name": names.get(c.author_user_id),
             "body": c.body, "created_at": c.created_at, "edited_at": c.edited_at,
             "can_edit": c.author_user_id == user.id, "can_delete": c.author_user_id == user.id or manage}
            for c in rows]


def add_comment(db: Session, user: User, t: Task, body: str) -> None:
    db.add(TaskComment(company_id=t.company_id, task_id=t.id, author_user_id=user.id, body=body))


def get_comment(db: Session, user: User, comment_id: int) -> tuple[TaskComment, Task, Project]:
    c = db.get(TaskComment, comment_id)
    if c is None or c.company_id != user.company_id:
        raise HTTPException(404, "Nie znaleziono komentarza")
    t, p = get_task(db, user, c.task_id)
    return c, t, p


def edit_comment(user: User, c: TaskComment, body: str) -> None:
    if c.author_user_id != user.id:
        raise HTTPException(403, "Komentarz poprawia tylko autor")
    c.body = body
    c.edited_at = now()


def delete_comment(db: Session, user: User, c: TaskComment, p: Project) -> None:
    if c.author_user_id != user.id and not can_manage(user, p):
        raise HTTPException(403, "Brak uprawnień do usunięcia komentarza")
    db.delete(c)


def history(db: Session, t: Task) -> list[dict]:
    rows = list(db.scalars(select(AuditLog).where(AuditLog.entity == "task", AuditLog.entity_id == t.id,
                                                  AuditLog.company_id == t.company_id).order_by(AuditLog.id)))
    users = _names(db, User, [r.user_id for r in rows])
    emp_ids = [int(v) for r in rows for v in (r.detail.get("assignee_employee_id") or []) if v]
    emp = {str(k): v for k, v in _names(db, Employee, emp_ids).items()}
    out = []
    for r in rows:
        detail = dict(r.detail)
        if "assignee_employee_id" in detail:
            detail["assignee_employee_id"] = [emp.get(v, v) if v else None for v in detail["assignee_employee_id"]]
        out.append({"ts": r.ts, "user_name": users.get(r.user_id), "action": r.action, "changes": detail})
    return out


# --- załączniki (KB5) ----------------------------------------------------------------------------------------------


def attachments(db: Session, user: User, t: Task, p: Project) -> list[dict]:
    rows = list(db.scalars(select(TaskAttachment).where(TaskAttachment.task_id == t.id).order_by(TaskAttachment.id)))
    names = _names(db, User, [a.uploaded_by for a in rows])
    manage = can_manage(user, p)
    return [{"id": a.id, **storage.file_out(a.file), "uploaded_by_name": names.get(a.uploaded_by),
             "created_at": a.created_at, "can_delete": manage or a.uploaded_by == user.id} for a in rows]


def add_attachment(db: Session, user: User, t: Task, upload) -> None:
    f = storage.save(db, user, upload)
    db.add(TaskAttachment(company_id=t.company_id, task_id=t.id, file_id=f.id, uploaded_by=user.id))
    audit(db, user, "attach", "task", t.id, file=f.original_name)


def get_attachment(db: Session, user: User, attachment_id: int) -> tuple[TaskAttachment, Task, Project]:
    a = db.get(TaskAttachment, attachment_id)
    if a is None or a.company_id != user.company_id:
        raise HTTPException(404, "Nie znaleziono załącznika")
    t, p = get_task(db, user, a.task_id)
    return a, t, p


def delete_attachment(db: Session, user: User, a: TaskAttachment, t: Task, p: Project) -> str:
    if a.uploaded_by != user.id and not can_manage(user, p):
        raise HTTPException(403, "Załącznik usuwa autor albo kierownik projektu")
    f = a.file
    audit(db, user, "detach", "task", t.id, file=f.original_name)
    db.delete(a)
    db.flush()
    db.delete(f)
    return f.storage_key


def detail(db: Session, user: User, t: Task, p: Project) -> dict:
    return {**task_out(db, user, t), "comments": comments(db, user, t, p), "history": history(db, t),
            "attachments": attachments(db, user, t, p)}
