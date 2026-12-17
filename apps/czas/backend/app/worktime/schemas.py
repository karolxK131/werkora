from __future__ import annotations

from datetime import date, datetime, time

from pydantic import BaseModel, Field, model_validator

from .rules import DAY_TYPES, WORK_TYPES

DayTypePattern = "^(" + "|".join(DAY_TYPES) + ")$"


class AllocationIn(BaseModel):
    category: str = Field(default="project", pattern="^(project|internal|other)$")
    project_id: int | None = None
    minutes: int = Field(gt=0, le=1440)
    note: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def _project(self):
        if self.category == "project" and self.project_id is None:
            raise ValueError("Wybierz projekt")
        if self.category != "project":
            self.project_id = None
        return self


class AllocationOut(BaseModel):
    category: str
    project_id: int | None
    project_name: str | None = None
    minutes: int
    note: str | None


class DayIn(BaseModel):
    work_date: date
    day_type: str = Field(pattern=DayTypePattern)
    start_time: time | None = None
    end_time: time | None = None
    break_minutes: int = Field(default=0, ge=0, le=720)
    comment: str | None = Field(default=None, max_length=500)
    allocations: list[AllocationIn] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def _hours(self):
        if self.day_type in WORK_TYPES:
            if self.start_time is None or self.end_time is None:
                raise ValueError(f"{self.work_date:%d.%m}: podaj godzinę rozpoczęcia i zakończenia")
        else:
            self.start_time = self.end_time = None
            self.break_minutes = 0
            self.allocations = []
        for t in (self.start_time, self.end_time):
            if t is not None and (t.second or t.microsecond):
                raise ValueError("Godziny z dokładnością do minuty")
        return self


class WeekIn(BaseModel):
    version: int = Field(ge=0)
    days: list[DayIn] = Field(max_length=7)
    employee_comment: str | None = Field(default=None, max_length=1000)


class CorrectionIn(BaseModel):
    version: int = Field(ge=1)
    days: list[DayIn] = Field(max_length=7)
    reason: str | None = Field(default=None, max_length=1000)


class VersionIn(BaseModel):
    version: int = Field(ge=1)


class RejectIn(BaseModel):
    version: int = Field(ge=1)
    reason: str = Field(min_length=3, max_length=1000)
    type: str = Field(default="rejected", pattern="^(rejected|correction_requested)$")
    days: list[date] = Field(default_factory=list, max_length=7)


class BulkApproveIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=200)


class ZeroWeekIn(BaseModel):
    employee_id: int
    week_start: date
    reason: str = Field(min_length=3, max_length=300)


class PrefillIn(BaseModel):
    source: str = Field(pattern="^(schedule|previous_week)$")


class DayOut(BaseModel):
    work_date: date
    day_type: str
    start_time: time | None
    end_time: time | None
    break_minutes: int
    worked_minutes: int
    night_minutes: int
    overtime_minutes: int = 0
    comment: str | None
    leave_request_id: int | None = None
    allocations: list[AllocationOut] = []


class CalendarDay(BaseModel):
    work_date: date
    holiday: str | None
    employed: bool
    scheduled: bool
    start_time: time | None
    end_time: time | None
    break_minutes: int


class WarningOut(BaseModel):
    code: str
    message: str
    work_date: date | None


class RevisionOut(BaseModel):
    revision_no: int
    changed_at: datetime
    user: str | None
    action: str
    reason: str | None
    status_before: str | None
    status_after: str


class TimesheetOut(BaseModel):
    id: int | None
    employee_id: int
    employee_name: str
    week_start: date
    status: str
    version: int
    total_minutes: int
    night_minutes: int
    employee_comment: str | None
    rejection_reason: str | None
    rejection_type: str | None
    submitted_at: datetime | None
    approved_at: datetime | None
    approved_by: str | None
    contract_type: str | None
    days: list[DayOut]
    calendar: list[CalendarDay]
    warnings: list[WarningOut]
    revisions: list[RevisionOut]
    locked_dates: list[date] = []
    can_edit: bool
    can_approve: bool


class TimesheetListItem(BaseModel):
    id: int
    employee_id: int
    employee_name: str
    week_start: date
    status: str
    total_minutes: int
    warnings_count: int
    submitted_at: datetime | None
    version: int


class MissingItem(BaseModel):
    employee_id: int
    employee_name: str
    status: str | None


class BulkResult(BaseModel):
    approved: list[int]
    skipped: list[dict]
