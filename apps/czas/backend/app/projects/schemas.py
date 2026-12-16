from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field, model_validator

StatusPattern = "^(planned|active|on_hold|completed|cancelled)$"


class ProjectIn(BaseModel):
    number: str | None = Field(default=None, max_length=40)
    name: str = Field(min_length=1, max_length=200)
    client_name: str | None = Field(default=None, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    start_date: date | None = None
    end_date: date | None = None
    status: str = Field(default="active", pattern=StatusPattern)
    budget_minutes: int | None = Field(default=None, ge=0, le=10_000_000)
    manager_user_id: int | None = None
    notes: str | None = Field(default=None, max_length=2000)
    estimate_project_id: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _dates(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("Data zakończenia projektu nie może być wcześniejsza niż data rozpoczęcia")
        self.number = (self.number or "").strip() or None
        return self


class MemberIn(BaseModel):
    employee_id: int


class EstimateJob(BaseModel):
    """Zlecenie z Wycen (wspólna baza Werkory)."""

    id: int
    number: str | None
    name: str
    status: str
    address: str | None
    client_id: int | None
    client_name: str | None


class EstimateJobs(BaseModel):
    enabled: bool
    items: list[EstimateJob]


class ProjectOut(BaseModel):
    id: int
    number: str | None
    name: str
    client_name: str | None
    location: str | None
    start_date: date | None
    end_date: date | None
    status: str
    budget_minutes: int | None
    manager_user_id: int | None
    manager_name: str | None
    notes: str | None
    approved_minutes: int
    total_minutes: int
    budget_percent: int | None
    members_count: int
    can_manage: bool
    estimate_project_id: int | None = None
    estimate: EstimateJob | None = None
    estimate_missing: bool = False


class MemberOut(BaseModel):
    employee_id: int
    name: str
    minutes: int | None  # None = godziny innych osób są ukryte przed zwykłym pracownikiem


class ProjectDetail(ProjectOut):
    members: list[MemberOut]


class BookableProject(BaseModel):
    id: int
    number: str | None
    name: str


TaskStatus = "^(todo|in_progress|review|done|cancelled)$"


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    due_date: date | None = None
    priority: str = Field(default="normal", pattern="^(low|normal|high|urgent)$")
    status: str = Field(default="todo", pattern=TaskStatus)
    assignee_employee_id: int | None = None

    @model_validator(mode="after")
    def _clean(self):
        self.title = self.title.strip()
        if not self.title:
            raise ValueError("Podaj tytuł zadania")
        self.description = (self.description or "").strip() or None
        return self


class TaskStatusIn(BaseModel):
    status: str = Field(pattern=TaskStatus)


class TaskMoveIn(BaseModel):
    status: str = Field(pattern=TaskStatus)
    position: int = Field(ge=0, le=10_000)


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=5000)

    @model_validator(mode="after")
    def _clean(self):
        self.body = self.body.strip()
        if not self.body:
            raise ValueError("Komentarz jest pusty")
        return self


class TaskOut(BaseModel):
    id: int
    project_id: int
    project_name: str
    project_number: str | None
    title: str
    description: str | None
    due_date: date | None
    priority: str
    status: str
    position: int
    assignee_employee_id: int | None
    assignee_name: str | None
    created_by_name: str | None
    created_at: datetime
    completed_at: datetime | None
    comments_count: int
    overdue: bool
    can_edit: bool
    can_change_status: bool


class CommentOut(BaseModel):
    id: int
    author_user_id: int
    author_name: str | None
    body: str
    created_at: datetime
    edited_at: datetime | None
    can_edit: bool
    can_delete: bool


class HistoryOut(BaseModel):
    ts: datetime
    user_name: str | None
    action: str
    changes: dict


class AttachmentOut(BaseModel):
    id: int
    file_name: str
    file_size: int
    content_type: str
    uploaded_by_name: str | None
    created_at: datetime
    can_delete: bool


class TaskDetail(TaskOut):
    comments: list[CommentOut]
    history: list[HistoryOut]
    attachments: list[AttachmentOut]
