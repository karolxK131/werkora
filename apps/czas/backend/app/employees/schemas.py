from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from .models import MVP_CONTRACT_TYPES

ContractPattern = "^(" + "|".join(MVP_CONTRACT_TYPES) + ")$"


class TermsIn(BaseModel):
    valid_from: date
    contract_type: str = Field(pattern=ContractPattern)
    contract_subtype: str | None = Field(default=None, max_length=40)
    fte: Decimal = Field(default=Decimal("1"), gt=0, le=1, decimal_places=4)
    working_time_system: str = Field(default="podstawowy", pattern="^(podstawowy|zadaniowy|ruchomy|brak)$")
    settlement_months: int = Field(default=1)
    schedule_id: int | None = None
    position_id: int | None = None
    team_id: int | None = None
    manager_user_id: int | None = None
    contractual_leave_days: int | None = Field(default=None, ge=0, le=60)
    change_reason: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def _rules(self):
        if self.settlement_months not in (1, 2, 3, 4, 6, 12):
            raise ValueError("Okres rozliczeniowy: 1, 2, 3, 4, 6 lub 12 miesięcy")
        if self.contract_type == "UZ":
            # Zlecenie: bez systemu czasu pracy i etatu z Kodeksu; ewidencja godzin (min. stawka godzinowa)
            self.working_time_system, self.fte = "brak", Decimal("1")
        elif self.working_time_system == "brak":
            raise ValueError("Umowa o pracę wymaga systemu czasu pracy")
        return self


class TermsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    valid_from: date
    valid_to: date | None
    contract_type: str
    contract_subtype: str | None
    fte: Decimal
    working_time_system: str
    settlement_months: int
    schedule_id: int | None
    position_id: int | None
    team_id: int | None
    manager_user_id: int | None
    requires_formal_record: bool
    leave_policy: str
    contractual_leave_days: int | None
    change_reason: str | None


class EmployeeBase(BaseModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    employee_no: str | None = Field(default=None, max_length=30)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)
    address_street: str | None = Field(default=None, max_length=200)
    address_postal_code: str | None = Field(default=None, max_length=10)
    address_city: str | None = Field(default=None, max_length=100)
    prior_seniority_months: int = Field(default=0, ge=0, le=720)
    education_seniority_months: int = Field(default=0, ge=0, le=96)
    notes: str | None = Field(default=None, max_length=2000)


class EmployeeCreateIn(EmployeeBase):
    cooperation_start: date
    terms: TermsIn

    @model_validator(mode="after")
    def _start(self):
        if self.terms.valid_from != self.cooperation_start:
            raise ValueError("Pierwsze warunki obowiązują od dnia rozpoczęcia współpracy")
        return self


class EmployeeUpdateIn(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    employee_no: str | None = Field(default=None, max_length=30)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)
    address_street: str | None = Field(default=None, max_length=200)
    address_postal_code: str | None = Field(default=None, max_length=10)
    address_city: str | None = Field(default=None, max_length=100)
    prior_seniority_months: int | None = Field(default=None, ge=0, le=720)
    education_seniority_months: int | None = Field(default=None, ge=0, le=96)
    notes: str | None = Field(default=None, max_length=2000)


class EmployeeListItem(BaseModel):
    id: int
    first_name: str
    last_name: str
    employee_no: str | None
    email: str | None
    phone: str | None
    status: str
    contract_type: str | None
    fte: Decimal | None
    position: str | None
    team: str | None
    team_id: int | None
    manager_user_id: int | None
    user_id: int | None


class EmployeeOut(EmployeeListItem):
    address_street: str | None
    address_postal_code: str | None
    address_city: str | None
    cooperation_start: date
    cooperation_end: date | None
    prior_seniority_months: int
    education_seniority_months: int
    notes: str | None
    current_terms: TermsOut | None


class DirectoryItem(BaseModel):
    """Informacje organizacyjne widoczne dla każdego pracownika (API_SPECIFICATION.md §2.1)."""

    id: int
    first_name: str
    last_name: str
    position: str | None
    team: str | None
    email: str | None
    phone: str | None


class EndCooperationIn(BaseModel):
    end_date: date
    reason: str = Field(min_length=1, max_length=300)


class AccountIn(BaseModel):
    email: EmailStr
    role: str = Field(default="EMPLOYEE", pattern="^(ADMIN|MANAGER|EMPLOYEE|ACCOUNTANT)$")


class LinkAccountIn(BaseModel):
    email: EmailStr


class HistoryItem(BaseModel):
    ts: str
    action: str
    entity: str
    user: str | None
    detail: dict
