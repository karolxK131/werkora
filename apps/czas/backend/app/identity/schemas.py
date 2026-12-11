from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from ..core.permissions import ROLES

RolePattern = "^(" + "|".join(ROLES) + ")$"


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: str = Field(max_length=200)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    name: str
    role: str
    active: bool
    must_change_password: bool
    last_login_at: datetime | None
    employee_id: int | None = None


class MeOut(UserOut):
    permissions: list[str]
    company_name: str
    werkora: bool = False  # konto Werkora: logowanie i hasło na platformie


class UserCreateIn(BaseModel):
    email: EmailStr
    name: str = Field(min_length=1, max_length=200)
    role: str = Field(pattern=RolePattern)


class UserUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    role: str | None = Field(default=None, pattern=RolePattern)
    active: bool | None = None


class UserCreatedOut(BaseModel):
    user: UserOut
    initial_password: str  # pokazywane raz; użytkownik zmienia je przy pierwszym logowaniu
