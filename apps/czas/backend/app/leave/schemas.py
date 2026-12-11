from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class LeaveTypeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    name: str
    applies_to: list[str]
    paid: bool
    has_entitlement: bool
    consumes_type_code: str | None
    annual_limit_days: float | None
    requires_approval: bool
    requires_document: bool
    staff_only: bool


class RequestIn(BaseModel):
    leave_type_id: int
    date_from: date
    date_to: date
    partial_minutes: int | None = Field(default=None, gt=0, le=720)
    reason: str | None = Field(default=None, max_length=1000)


class StaffRequestIn(RequestIn):
    employee_id: int


class CommentIn(BaseModel):
    comment: str = Field(min_length=3, max_length=1000)


class CancelIn(BaseModel):
    comment: str | None = Field(default=None, max_length=1000)


class PreviewDay(BaseModel):
    work_date: date
    minutes: int


class PreviewOut(BaseModel):
    days: list[PreviewDay]
    total_minutes: int
    working_days: int
    balance: dict | None
    consumes_balance: dict | None


class RequestOut(BaseModel):
    id: int
    employee_id: int
    employee_name: str
    leave_type_id: int
    leave_type: str
    code: str
    date_from: date
    date_to: date
    partial_minutes: int | None
    total_minutes: int
    working_days: int
    status: str
    reason: str | None
    decision_comment: str | None
    decided_by: str | None
    decided_at: datetime | None
    created_at: datetime
    balance: dict | None
    can_decide: bool
    can_cancel: bool


class CalendarItem(BaseModel):
    id: int | None
    employee_id: int
    employee_name: str
    date_from: date
    date_to: date
    status: str
    leave_type: str | None


class RecalculateIn(BaseModel):
    year: int = Field(ge=2000, le=2100)
    employee_ids: list[int] | None = None


class EntitlementPatch(BaseModel):
    adjustment_minutes: int | None = Field(default=None, ge=-100_000, le=100_000)
    carried_over_minutes: int | None = Field(default=None, ge=0, le=200_000)
    reason: str | None = Field(default=None, max_length=500)
    confirm: bool | None = None


class EntitlementOut(BaseModel):
    id: int
    employee_id: int
    employee_name: str
    leave_type: str
    code: str
    year: int
    entitled_minutes: int
    carried_over_minutes: int
    carry_manual: bool
    adjustment_minutes: int
    adjustment_reason: str | None
    used_minutes: int
    planned_minutes: int
    remaining_minutes: int
    day_minutes: int
    status: str
    calculation: dict
