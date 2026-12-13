"""Hasła, sesje w cookie HttpOnly z CSRF, limit prób logowania i kontrola uprawnień.

Przeniesione z programu wyceny (etap 4a) i uproszczone do jednej firmy:
- cookie ``kadry_session`` (HttpOnly, SameSite=Lax, Secure w produkcji) z losowym tokenem; w bazie skrót;
- zapisy z cookie wymagają nagłówka ``X-CSRF-Token`` równego cookie ``kadry_csrf`` (double-submit);
- ``Authorization: Bearer`` dla narzędzi i testów (bez CSRF – przeglądarka go nie wysyła sama);
- ``token_version``: zmiana hasła lub roli kończy wszystkie sesje konta.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import string
from datetime import UTC, datetime, timedelta
from functools import cache
from pathlib import Path

import bcrypt
from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..identity.models import LoginAttempt, User, UserSession
from .config import settings
from .db import get_db
from .permissions import PERMISSIONS, allowed

SESSION_COOKIE = "kadry_session"
CSRF_COOKIE = "kadry_csrf"
CSRF_HEADER = "X-CSRF-Token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

# ---------------- hasła ----------------

MIN_PASSWORD_LEN = 12


@cache
def common_passwords() -> frozenset[str]:
    f = Path(__file__).parent / "data" / "common_passwords.txt"
    return frozenset(line.strip().lower() for line in f.read_text(encoding="utf-8").splitlines()
                     if line.strip() and not line.startswith("#"))


def password_problem(pw: str, email: str | None = None) -> str | None:
    if len(pw) < MIN_PASSWORD_LEN:
        return f"Hasło musi mieć co najmniej {MIN_PASSWORD_LEN} znaków"
    if pw.lower() in common_passwords() or len(set(pw)) < 4:
        return "To hasło jest zbyt popularne lub przewidywalne – wybierz inne"
    if email and len(local := email.split("@")[0].lower()) >= 4 and local in pw.lower():
        return "Hasło nie może zawierać nazwy konta z adresu e-mail"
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


def generate_password(length: int = 16) -> str:
    """Losowe hasło startowe spełniające politykę (litery + cyfry + znak specjalny)."""
    alphabet = string.ascii_letters + string.digits
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(length - 2)) + "-" + secrets.choice(string.digits)
        if password_problem(pw) is None:
            return pw


# ---------------- limit prób logowania ----------------

LOGIN_LIMIT_ACCOUNT = 5
LOGIN_LIMIT_IP = 20
LOGIN_WINDOW_S = 60
TOO_MANY = "Zbyt wiele nieudanych prób logowania. Spróbuj ponownie za minutę."


def _now() -> datetime:
    return datetime.now(UTC)


def _key(kind: str, value: str) -> str:
    return hmac.new(settings.secret_key.encode(), f"{kind}:{value}".encode(), hashlib.sha256).hexdigest()


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "?"


def login_blocked(db: Session, email: str, ip: str) -> bool:
    since = _now() - timedelta(seconds=LOGIN_WINDOW_S)
    n_acc = db.scalar(select(func.count()).select_from(LoginAttempt).where(
        LoginAttempt.account_key == _key("acc", email), LoginAttempt.ts > since))
    n_ip = db.scalar(select(func.count()).select_from(LoginAttempt).where(
        LoginAttempt.ip_key == _key("ip", ip), LoginAttempt.ts > since))
    return n_acc >= LOGIN_LIMIT_ACCOUNT or n_ip >= LOGIN_LIMIT_IP


def record_failed_login(db: Session, email: str, ip: str) -> None:
    db.execute(delete(LoginAttempt).where(LoginAttempt.ts < _now() - timedelta(days=1)))
    db.add(LoginAttempt(account_key=_key("acc", email), ip_key=_key("ip", ip)))
    db.commit()


def clear_failed_logins(db: Session, email: str) -> None:
    db.execute(delete(LoginAttempt).where(LoginAttempt.account_key == _key("acc", email)))


# ---------------- sesje ----------------


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db: Session, user: User, request: Request | None = None) -> tuple[str, UserSession]:
    token = secrets.token_urlsafe(32)
    db.execute(delete(UserSession).where(UserSession.expires_at < _now()))
    s = UserSession(token_hash=_hash(token), csrf_token=secrets.token_urlsafe(24), user_id=user.id,
                    token_version=user.token_version or 0,
                    expires_at=_now() + timedelta(hours=settings.session_hours),
                    user_agent=(request.headers.get("user-agent", "") if request else "")[:200])
    db.add(s)
    db.flush()
    return token, s


def set_session_cookies(response: Response, token: str, s: UserSession) -> None:
    max_age, secure = settings.session_hours * 3600, settings.is_production
    response.set_cookie(SESSION_COOKIE, token, max_age=max_age, httponly=True, samesite="lax", secure=secure, path="/")
    response.set_cookie(CSRF_COOKIE, s.csrf_token, max_age=max_age, httponly=False, samesite="lax", secure=secure,
                        path="/")


def clear_session_cookies(response: Response) -> None:
    for name in (SESSION_COOKIE, CSRF_COOKIE):
        response.delete_cookie(name, path="/")


def end_sessions(db: Session, user_id: int, except_id: int | None = None) -> int:
    stmt = delete(UserSession).where(UserSession.user_id == user_id)
    if except_id is not None:
        stmt = stmt.where(UserSession.id != except_id)
    return db.execute(stmt).rowcount or 0


def _token_from(request: Request) -> tuple[str | None, bool]:
    h = request.headers.get("authorization", "")
    if h.lower().startswith("bearer "):
        return h[7:].strip(), False
    return request.cookies.get(SESSION_COOKIE), True


def current_session(request: Request, db: Session = Depends(get_db)) -> UserSession:
    token, from_cookie = _token_from(request)
    if not token:
        from ..identity import platform  # Werkora: wspólne logowanie (krok 3a)

        if platform.has_platform_cookie(request):
            return platform.platform_session(request, db)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Zaloguj się")
    s = db.scalar(select(UserSession).where(UserSession.token_hash == _hash(token)))
    if s is None or s.expires_at <= _now():
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sesja wygasła – zaloguj się ponownie")
    if from_cookie and request.method not in SAFE_METHODS:
        sent = request.headers.get(CSRF_HEADER, "")
        if not sent or not hmac.compare_digest(sent, s.csrf_token):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Brak lub błędny token CSRF – odśwież stronę")
    if (_now() - s.last_seen_at).total_seconds() > 300:
        s.last_seen_at = _now()
        db.commit()
    return s


# Trasy dostępne przy wymuszonej zmianie hasła.
PASSWORD_CHANGE_PATHS = {"/api/v1/me", "/api/v1/auth/change-password", "/api/v1/auth/logout",
                         "/api/v1/auth/logout-all"}
PASSWORD_CHANGE_REQUIRED = "Wymagana zmiana hasła przed dalszą pracą"


def current_user(request: Request, s: UserSession = Depends(current_session), db: Session = Depends(get_db)) -> User:
    user = db.get(User, s.user_id)
    if user is None or not user.active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Nieaktywne konto")
    if s.token_version != (user.token_version or 0):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sesja unieważniona – zaloguj się ponownie")
    if user.must_change_password and request.url.path not in PASSWORD_CHANGE_PATHS:
        raise HTTPException(status.HTTP_403_FORBIDDEN, PASSWORD_CHANGE_REQUIRED)
    user.session_id = s.id  # atrybut pomocniczy (nie kolumna)
    from .tenancy import set_context  # RLS: dalsze zapytania żądania widzą tylko dane tej firmy

    set_context(db, company_id=user.company_id)
    from ..org.models import Company

    tenant = db.scalar(select(Company.tenant_id).where(Company.id == user.company_id))
    if tenant is not None:
        set_context(db, tenant_id=tenant)  # wspólne tabele Wycen (RLS na app.tenant_id)
    return user


def require(perm: str):
    """Zależność trasy: wymagane uprawnienie z permissions.PERMISSIONS."""
    if perm not in PERMISSIONS:
        raise ValueError(f"Nieznane uprawnienie {perm}")

    def dep(user: User = Depends(current_user)) -> User:
        if not allowed(user.role, perm):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Brak uprawnień")
        return user

    dep.perm = perm
    dep.__name__ = f"require_{perm.replace('.', '_')}"
    return dep
