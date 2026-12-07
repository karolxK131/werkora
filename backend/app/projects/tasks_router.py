from datetime import date

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..core.security import require
from ..files import storage
from ..identity.models import User
from . import tasks
from .schemas import CommentIn, TaskDetail, TaskIn, TaskMoveIn, TaskOut, TaskStatusIn
from .service import get_project

router = APIRouter(prefix="/api/v1", tags=["zadania"])
AUTH = require("authenticated")


@router.get("/me/tasks", response_model=list[TaskOut])
def my_tasks(include_done: bool = False, user: User = Depends(AUTH), db: Session = Depends(get_db)):
    """Zadania, których jestem wykonawcą – domyślnie tylko otwarte."""
    return tasks.my_tasks(db, user, include_done)


@router.get("/projects/{project_id}/tasks", response_model=list[TaskOut])
def project_tasks(project_id: int,
                  status: str | None = Query(default=None, pattern="^(open|todo|in_progress|review|done|cancelled)$"),
                  assignee: int | None = None, user: User = Depends(AUTH), db: Session = Depends(get_db)):
    return tasks.list_for_project(db, user, get_project(db, user, project_id), status, assignee)


@router.post("/projects/{project_id}/tasks", response_model=TaskDetail, status_code=201)
def create_task(project_id: int, body: TaskIn, user: User = Depends(AUTH), db: Session = Depends(get_db)):
    p = get_project(db, user, project_id)
    t = tasks.create(db, user, p, body.model_dump())
    db.commit()
    return tasks.detail(db, user, t, p)


@router.get("/tasks/calendar", response_model=list[TaskOut])
def tasks_calendar(date_from: date, date_to: date, project_id: int | None = None, mine: bool = False,
                   user: User = Depends(AUTH), db: Session = Depends(get_db)):
    """Kalendarz: zadania z terminem w zakresie (najwyżej 100 dni), z widocznych projektów."""
    return tasks.calendar(db, user, date_from, date_to, project_id, mine)


@router.get("/tasks/{task_id}", response_model=TaskDetail)
def get_task(task_id: int, user: User = Depends(AUTH), db: Session = Depends(get_db)):
    return tasks.detail(db, user, *tasks.get_task(db, user, task_id))


@router.put("/tasks/{task_id}", response_model=TaskDetail)
def update_task(task_id: int, body: TaskIn, user: User = Depends(AUTH), db: Session = Depends(get_db)):
    t, p = tasks.get_task(db, user, task_id)
    tasks.update(db, user, t, p, body.model_dump())
    db.commit()
    return tasks.detail(db, user, t, p)


@router.post("/tasks/{task_id}/status", response_model=TaskDetail)
def task_status(task_id: int, body: TaskStatusIn, user: User = Depends(AUTH), db: Session = Depends(get_db)):
    t, p = tasks.get_task(db, user, task_id)
    tasks.change_status(db, user, t, p, body.status)
    db.commit()
    return tasks.detail(db, user, t, p)


@router.post("/tasks/{task_id}/move", response_model=TaskOut)
def move_task(task_id: int, body: TaskMoveIn, user: User = Depends(AUTH), db: Session = Depends(get_db)):
    """Kanban: przeniesienie do kolumny (status) i na miejsce w kolumnie."""
    t, p = tasks.get_task(db, user, task_id)
    tasks.move(db, user, t, p, body.status, body.position)
    db.commit()
    return tasks.task_out(db, user, t)


@router.delete("/tasks/{task_id}", status_code=204)
def delete_task(task_id: int, user: User = Depends(AUTH), db: Session = Depends(get_db)):
    t, p = tasks.get_task(db, user, task_id)
    keys = tasks.delete(db, user, t, p)
    db.commit()
    for k in keys:
        storage.discard(k)
    return Response(status_code=204)


@router.post("/tasks/{task_id}/attachments", response_model=TaskDetail, status_code=201)
def add_attachment(task_id: int, file: UploadFile = File(), user: User = Depends(AUTH),
                   db: Session = Depends(get_db)):
    t, p = tasks.get_task(db, user, task_id)
    tasks.add_attachment(db, user, t, file)
    db.commit()
    return tasks.detail(db, user, t, p)


@router.get("/task-attachments/{attachment_id}/download")
def download_attachment(attachment_id: int, user: User = Depends(AUTH), db: Session = Depends(get_db)):
    a, _, _ = tasks.get_attachment(db, user, attachment_id)
    return storage.download(a.file)


@router.delete("/task-attachments/{attachment_id}", response_model=TaskDetail)
def delete_attachment(attachment_id: int, user: User = Depends(AUTH), db: Session = Depends(get_db)):
    a, t, p = tasks.get_attachment(db, user, attachment_id)
    key = tasks.delete_attachment(db, user, a, t, p)
    db.commit()
    storage.discard(key)
    return tasks.detail(db, user, t, p)


@router.post("/tasks/{task_id}/comments", response_model=TaskDetail, status_code=201)
def add_comment(task_id: int, body: CommentIn, user: User = Depends(AUTH), db: Session = Depends(get_db)):
    t, p = tasks.get_task(db, user, task_id)
    tasks.add_comment(db, user, t, body.body)
    db.commit()
    return tasks.detail(db, user, t, p)


@router.put("/task-comments/{comment_id}", response_model=TaskDetail)
def edit_comment(comment_id: int, body: CommentIn, user: User = Depends(AUTH), db: Session = Depends(get_db)):
    c, t, p = tasks.get_comment(db, user, comment_id)
    tasks.edit_comment(user, c, body.body)
    db.commit()
    return tasks.detail(db, user, t, p)


@router.delete("/task-comments/{comment_id}", response_model=TaskDetail)
def delete_comment(comment_id: int, user: User = Depends(AUTH), db: Session = Depends(get_db)):
    c, t, p = tasks.get_comment(db, user, comment_id)
    tasks.delete_comment(db, user, c, p)
    db.commit()
    return tasks.detail(db, user, t, p)
