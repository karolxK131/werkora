from __future__ import annotations

from datetime import date, time

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CompanyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    tax_id: str | None
    address: str | None
    timezone: str
    report_currency: str


class CompanyIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    tax_id: str | None = Field(default=None, max_length=20)
    address: str | None = Field(default=None, max_length=500)


class SettingsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    night_start: time
    default_settlement_months: int
    overtime_annual_limit_h: int
    fx_policy: str
    require_full_allocation: bool


class SettingsIn(BaseModel):
    night_start: time | None = None
    default_settlement_months: int | None = Field(default=None, ge=1, le=12)
    overtime_annual_limit_h: int | None = Field(default=None, ge=0, le=416)
    require_full_allocation: bool | None = None


class HolidayOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    date: date
    name: str


class NamedIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)

    @field_validator("name")
    @classmethod
    def _trim(cls, v: str) -> str:
        v = " ".join(v.split())  # bez spacji na brzegach i podwójnych spacji w środku
        if not v:
            raise ValueError("Podaj nazwę")
        return v


class TeamIn(NamedIn):
    manager_user_id: int | None = None


class TeamOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    manager_user_id: int | None


class PositionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str


class ScheduleDayIO(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    day_index: int = Field(ge=0, le=6)
    is_working: bool
    start_time: time | None = None
    end_time: time | None = None
    break_min: int = Field(default=0, ge=0, le=240)


class ScheduleIn(NamedIn):
    daily_norm_min: int = Field(default=480, ge=1, le=720)
    days: list[ScheduleDayIO]


class ScheduleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    daily_norm_min: int
    days: list[ScheduleDayIO]
