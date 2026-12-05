"""Logowanie (JWT) i kontrola dostępu oparta na rolach."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import AuditLog, Tenant, TenantMember, User
from .tenancy import set_tenant

SECRET_KEY = settings.secret_key
ALGO = "HS256"
TOKEN_HOURS = settings.token_hours

oauth2 = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

# Hasła, które były publicznie zapisane w skryptach lub dokumentacji (E1-05). Logowanie takim hasłem
# wymusza jego zmianę; nie można też ustawić ich jako nowego hasła.
KNOWN_DEFAULT_PASSWORDS = {"Admin12345"}
MIN_PASSWORD_LEN = 10
# Ścieżki dostępne, gdy konto ma wymuszoną zmianę hasła.
PASSWORD_CHANGE_PATHS = {"/api/auth/me", "/api/auth/change-password"}
PASSWORD_CHANGE_REQUIRED = "Wymagana zmiana hasła przed dalszą pracą"


def password_problem(pw: str) -> str | None:
    if len(pw) < MIN_PASSWORD_LEN:
        return f"Hasło musi mieć co najmniej {MIN_PASSWORD_LEN} znaków"
    if pw in KNOWN_DEFAULT_PASSWORDS:
        return "To hasło jest publicznie znane – wybierz inne"
    if pw.isdigit() or pw.isalpha():
        return "Hasło musi zawierać litery i cyfry lub znaki specjalne"
    return None


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except ValueError:
        return False


# Rola w firmie (etap 3) → dotychczasowe poziomy uprawnień. Pełny model ról (Owner, Employee bez kosztów)
# – etap 4 (EMPLOYEE_ROLE_SECURITY_SPEC.md).
LEGACY_ROLE = {"owner": "admin", "admin": "admin", "estimator": "estimator", "employee": "viewer"}
ROLE_FROM_LEGACY = {"admin": "admin", "estimator": "estimator", "viewer": "employee"}


def memberships(db: Session, user: User) -> list[TenantMember]:
    return list(db.scalars(select(TenantMember).join(Tenant).where(
        TenantMember.user_id == user.id, TenantMember.active.is_(True), Tenant.status == "active")
        .order_by(TenantMember.id)))


def default_tenant(db: Session, user: User):
    ms = memberships(db, user)
    return ms[0].tenant_id if ms else None


def create_token(user: User, tenant_id=None) -> str:
    exp = datetime.now(timezone.utc) + timedelta(hours=TOKEN_HOURS)
    payload = {"sub": str(user.id), "tv": user.token_version or 0, "exp": exp}
    if tenant_id:
        payload["tid"] = str(tenant_id)
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGO)


def current_user(request: Request, token: str = Depends(oauth2), db: Session = Depends(get_db)) -> User:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGO])
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sesja wygasła – zaloguj się ponownie")
    user = db.get(User, int(payload["sub"]))
    if user is None or not user.active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Nieaktywne konto")
    if payload.get("tv", 0) != (user.token_version or 0):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sesja unieważniona (zmiana hasła) – zaloguj się ponownie")
    if user.must_change_password and request.url.path not in PASSWORD_CHANGE_PATHS:
        raise HTTPException(status.HTTP_403_FORBIDDEN, PASSWORD_CHANGE_REQUIRED)
    # Aktywna firma: z tokenu, sprawdzana z członkostwem przy KAŻDYM żądaniu (odebranie dostępu działa od razu)
    user.tenant_id, user.tenant_role, user.role_level = None, None, None
    tid = payload.get("tid")
    if tid:
        m = db.scalar(select(TenantMember).join(Tenant).where(
            TenantMember.user_id == user.id, TenantMember.tenant_id == _uuid(tid),
            TenantMember.active.is_(True), Tenant.status == "active"))
        if m is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Brak dostępu do tej firmy – zaloguj się ponownie")
        user.tenant_id, user.tenant_role, user.role_level = m.tenant_id, m.role, LEGACY_ROLE[m.role]
        set_tenant(db, m.tenant_id)
        if m.role == "employee":
            _employee_gate(request)
    elif request.url.path not in TENANTLESS_PATHS:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Konto nie należy do żadnej aktywnej firmy")
    return user


TENANTLESS_PATHS = PASSWORD_CHANGE_PATHS | {"/api/session/tenant"}


def _uuid(v):
    import uuid
    try:
        return uuid.UUID(str(v))
    except ValueError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Nieprawidłowy token") from None


EDITOR_ROLES = ("admin", "estimator")  # poziomy (role_level) – zgodność z kodem sprzed etapu 4


def _employee_gate(request: Request) -> None:
    """Employee: tylko trasy z permissions.EMPLOYEE_ROUTES (domyślnie odmowa, przed kodem trasy).
    Lista dozwolonych pól odpowiedzi trafia do request.state – stosuje ją warstwa pośrednia w main.py."""
    from .permissions import EMPLOYEE_ROUTES

    route = request.scope.get("route")
    key = (request.method, getattr(route, "path", request.url.path))
    if key not in EMPLOYEE_ROUTES:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Rola pracownika ma dostęp tylko do podglądu bez kosztów")
    request.state.employee_view = EMPLOYEE_ROUTES[key]


MESSAGES = {"edit": "Brak uprawnień do edycji", "manage": "Wymagane uprawnienia administratora",
            "owner": "Wymagana rola właściciela firmy", "costs": "Brak uprawnień do danych kosztowych",
            "view": "Brak dostępu"}


def require(perm: str):
    """Zależność trasy: wymagane uprawnienie z permissions.PERMISSIONS (jedno miejsce decyzji)."""
    from .permissions import PERMISSIONS, allowed

    if perm not in PERMISSIONS:
        raise ValueError(f"Nieznane uprawnienie {perm}")

    def dep(user: User = Depends(current_user)) -> User:
        if not allowed(user.tenant_role, perm):
            raise HTTPException(status.HTTP_403_FORBIDDEN, MESSAGES[perm])
        return user

    dep.perm = perm
    dep.__name__ = f"require_{perm}"
    return dep


editor = require("edit")
admin = require("manage")
owner = require("owner")
costs = require("costs")


def audit(db: Session, user: User | None, action: str, entity: str, entity_id: int | None = None,
          project_id: int | None = None, **detail) -> None:
    db.add(AuditLog(user_id=user.id if user else None, action=action, entity=entity, entity_id=entity_id,
                    project_id=project_id, detail=detail))
