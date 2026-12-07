from __future__ import annotations

from datetime import date, time

from pydantic import BaseModel, ConfigDict, Field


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


class SettingsIn(BaseModel):
    night_start: time | None = None
    default_settlement_months: int | None = Field(default=None, ge=1, le=12)
    overtime_annual_limit_h: int | None = Field(default=None, ge=0, le=416)


class HolidayOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    date: date
    name: str
