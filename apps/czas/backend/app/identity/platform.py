"""Werkora (krok 3a): wspólne logowanie – Czas pracy przyjmuje sesję platformy Werkora.

Gdy ustawione są ``PLATFORM_URL`` i ``PLATFORM_TENANT_ID``, żądanie bez własnej sesji Czasu pracy, ale
z cookie sesji Werkora (``wyceny_session``), jest sprawdzane na platformie: ``GET {PLATFORM_URL}/api/platform/me``
z tym samym cookie (połączenie serwer–serwer). Platforma jest jedynym źródłem prawdy o koncie, firmie i roli:

* firma platformy musi być tą, do której należy ta instalacja Czasu pracy (``PLATFORM_TENANT_ID``) –
  Czas pracy nadal obsługuje jedną firmę (ADR-02) aż do pełnego scalenia (UUID + RLS, krok 3b);
* firma musi mieć moduł TIME, a użytkownik rolę w nim (właściciel / administrator firmy albo rola TIME);
* konto Czasu pracy jest odnajdywane po ``platform_user_id`` albo e-mailu, a przy pierwszym wejściu
  zakładane – bez hasła (logowanie tylko przez Werkora); rola jest aktualizowana przy każdym sprawdzeniu.

Zapisy wymagają nagłówka ``X-CSRF-Token`` równego cookie ``wyceny_csrf`` (double-submit, jak na platformie).
Wynik sprawdzenia jest pamiętany ``CACHE_SECONDS`` sekund (odebranie dostępu działa najpóźniej po tym czasie).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.config import settings
from ..core.permissions import ACCOUNTANT, ADMIN, EMPLOYEE, MANAGER, OWNER
from .models import User, UserSession

SESSION_COOKIES = ("__Host-wyceny_session", "wyceny_session")
CSRF_COOKIES = ("__Host-wyceny_csrf", "wyceny_csrf")
CACHE_SECONDS = 30
TIMEOUT_SECONDS = 5
# Rola na platformie → rola w Czasie pracy. Właściciel firmy = szef (OWNER).
FIRM_ROLE = {"owner": OWNER, "admin": ADMIN}
TIME_ROLE = {"admin": ADMIN, "manager": MANAGER, "employee": EMPLOYEE, "accountant": ACCOUNTANT}
NO_ACCESS = "Nie masz dostępu do modułu Czas pracy"
OTHER_FIRM = "To konto należy do innej firmy niż ten Czas pracy"
UNUSABLE_PASSWORD = "!werkora"  # nie jest skrótem bcrypt – logowanie hasłem w Czasie pracy niemożliwe


@dataclass(frozen=True)
class PlatformIdentity:
    user_id: int
    email: str
    name: str
    tenant_id: str
    role: str  # rola w Czasie pracy (OWNER/ADMIN/…)


_cache: dict[str, tuple[float, PlatformIdentity | int]] = {}
_lock = threading.Lock()


def enabled() -> bool:
    return bool(settings.platform_url and settings.platform_tenant_id)


def _cookie(request: Request, names: tuple[str, ...]) -> tuple[str, str] | None:
    for n in names:
        v = request.cookies.get(n)
        if v:
            return n, v
    return None


def has_platform_cookie(request: Request) -> bool:
    return enabled() and _cookie(request, SESSION_COOKIES) is not None


def fetch_me(cookie_name: str, cookie_value: str) -> tuple[int, dict | None]:
    """GET /api/platform/me na platformie z cookie sesji. Zwraca (status HTTP, treść)."""
    req = urllib.request.Request(f"{settings.platform_url}/api/platform/me",
                                 headers={"Cookie": f"{cookie_name}={cookie_value}", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as r:  # noqa: S310 – adres z konfiguracji
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, None
    except (urllib.error.URLError, TimeoutError, ValueError):
        return 503, None


def identity_from(body: dict) -> PlatformIdentity | int:
    """Treść /api/platform/me → tożsamość w Czasie pracy albo kod błędu HTTP."""
    tenant = body.get("tenant") or {}
    if str(tenant.get("id", "")).lower() != settings.platform_tenant_id:
        return 403
    time_mod = next((m for m in body.get("modules", []) if m.get("code") == "TIME"), None)
    if time_mod is None:
        return 404  # brak modułu albo roli – zamieniane na 403 z komunikatem NO_ACCESS
    firm_role = tenant.get("role")
    role = FIRM_ROLE.get(firm_role) or TIME_ROLE.get(time_mod.get("role", ""))
    if role is None:
        return 404
    u = body.get("user") or {}
    return PlatformIdentity(user_id=int(u["id"]), email=str(u["email"]).strip().lower(), name=str(u.get("name") or ""),
                            tenant_id=settings.platform_tenant_id, role=role)


def resolve(request: Request) -> PlatformIdentity:
    c = _cookie(request, SESSION_COOKIES)
    if c is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Zaloguj się")
    key = hashlib.sha256(f"{c[0]}={c[1]}".encode()).hexdigest()
    now = time.monotonic()
    with _lock:
        hit = _cache.get(key)
    if hit and now - hit[0] < CACHE_SECONDS:
        result = hit[1]
    else:
        code, body = fetch_me(*c)
        if code == 200 and body is not None:
            result = identity_from(body)
        elif code in (401, 403):
            result = 401
        else:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                                "Platforma Werkora jest niedostępna – spróbuj za chwilę")
        with _lock:
            _cache[key] = (now, result)
            if len(_cache) > 5000:
                _cache.clear()
    if result == 401:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sesja Werkora wygasła – zaloguj się ponownie")
    if result == 403:
        raise HTTPException(status.HTTP_403_FORBIDDEN, OTHER_FIRM)
    if result == 404:
        raise HTTPException(status.HTTP_403_FORBIDDEN, NO_ACCESS)
    assert isinstance(result, PlatformIdentity)
    return result


def check_csrf(request: Request) -> None:
    from ..core.security import CSRF_HEADER, SAFE_METHODS

    if request.method in SAFE_METHODS:
        return
    c = _cookie(request, CSRF_COOKIES)
    sent = request.headers.get(CSRF_HEADER, "")
    if c is None or not sent or not hmac.compare_digest(sent, c[1]):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Brak lub błędny token CSRF – odśwież stronę")


def local_user(db: Session, ident: PlatformIdentity) -> User:
    """Konto Czasu pracy dla tożsamości platformy (odnalezione albo założone); rola z platformy."""
    from ..core.audit import audit
    from ..org.models import Company

    company = db.scalar(select(Company).order_by(Company.id).limit(1))
    if company is None:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Czas pracy nie ma jeszcze firmy – operator uruchamia python -m app.setup")
    u = db.scalar(select(User).where(User.platform_user_id == ident.user_id))
    if u is None:
        u = db.scalar(select(User).where(User.company_id == company.id, func.lower(User.email) == ident.email))
    created = u is None
    if u is None:
        u = User(company_id=company.id, email=ident.email, name=ident.name or ident.email, role=ident.role,
                 password_hash=UNUSABLE_PASSWORD, must_change_password=False, active=True)
        db.add(u)
    changed = created or u.platform_user_id != ident.user_id or u.role != ident.role or not u.active
    if changed:
        if ident.role == OWNER and u.role != OWNER:
            # dokładnie jeden szef w firmie: poprzedni szef zostaje administratorem
            for other in db.scalars(select(User).where(User.company_id == company.id, User.role == OWNER,
                                                       User.id != (u.id or 0))):
                other.role = ADMIN
            db.flush()
        u.platform_user_id, u.role, u.active, u.must_change_password = ident.user_id, ident.role, True, False
        if ident.name:
            u.name = ident.name
        db.flush()
        audit(db, u, "platform_login" if created else "platform_sync", "user", u.id, role=u.role)
        db.commit()
    return u


def platform_session(request: Request, db: Session) -> UserSession:
    """Sesja przejściowa (bez zapisu w bazie) dla żądania uwierzytelnionego przez platformę."""
    ident = resolve(request)
    check_csrf(request)
    u = local_user(db, ident)
    now = datetime.now(UTC)
    return UserSession(id=None, token_hash="", csrf_token="", user_id=u.id, token_version=u.token_version or 0,
                       created_at=now, last_seen_at=now, expires_at=now + timedelta(minutes=5))
