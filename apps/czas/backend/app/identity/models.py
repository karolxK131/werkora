from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, ForeignKey, Index, Integer, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from ..core.columns import TS, CompanyMixin, TimestampMixin, now
from ..core.db import Base
from ..core.permissions import ROLES


class User(CompanyMixin, TimestampMixin, Base):
    """Konto logowania. Konto ≠ pracownik: powiązanie z kartoteką (employee_id) dochodzi w etapie 3."""

    __tablename__ = "users"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    email: Mapped[str] = mapped_column(String(254))
    name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=True)
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    last_login_at: Mapped[datetime | None] = mapped_column(TS)
    # konto ↔ kartoteka (księgowa zewnętrzna może nie mieć kartoteki)
    employee_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("employees.id"), unique=True)
    # Werkora: identyfikator konta na platformie (wspólne logowanie, app/identity/platform.py)
    # Werkora: konto platformy (public.users.id); ta sama osoba może mieć konto w kilku firmach
    platform_user_id: Mapped[int | None] = mapped_column(BigInteger)

    __table_args__ = (
        UniqueConstraint("company_id", "email", name="uq_users_company_email"),
        UniqueConstraint("company_id", "platform_user_id", name="uq_users_company_platform_user"),
        CheckConstraint("role IN (" + ", ".join(f"'{r}'" for r in ROLES) + ")", name="ck_users_role"),
        CheckConstraint("email = lower(email)", name="ck_users_email_lower"),
        # dokładnie jeden szef w firmie (przekazanie roli: identity.service.transfer_owner)
        Index("uq_users_one_owner", "company_id", unique=True, postgresql_where=text("role = 'OWNER'")),
    )


class UserSession(Base):
    """Sesja po stronie serwera: w bazie tylko skrót SHA-256 tokenu z cookie."""

    __tablename__ = "user_sessions"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    csrf_token: Mapped[str] = mapped_column(String(64))
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_version: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(TS, default=now)
    last_seen_at: Mapped[datetime] = mapped_column(TS, default=now)
    expires_at: Mapped[datetime] = mapped_column(TS, index=True)
    user_agent: Mapped[str] = mapped_column(String(200), default="")


class LoginAttempt(Base):
    """Nieudane próby logowania (klucze HMAC zamiast adresów e-mail i IP)."""

    __tablename__ = "login_attempts"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    account_key: Mapped[str] = mapped_column(String(64), index=True)
    ip_key: Mapped[str] = mapped_column(String(64), index=True)
    ts: Mapped[datetime] = mapped_column(TS, default=now, index=True)
