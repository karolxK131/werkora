from __future__ import annotations

from datetime import date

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

    @model_validator(mode="after")
    def _dates(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("Data zakończenia przed rozpoczęciem")
        self.number = (self.number or "").strip() or None
        return self


class MemberIn(BaseModel):
    employee_id: int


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


class MemberOut(BaseModel):
    employee_id: int
    name: str
    minutes: int


class ProjectDetail(ProjectOut):
    members: list[MemberOut]


class BookableProject(BaseModel):
    id: int
    number: str | None
    name: str
