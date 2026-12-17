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
Wynik sprawdzenia jest pamiętany ``CACHE_SECONDS`` sekund, ale tylko dla odczytów – każdy zapis (POST/PUT/PATCH/DELETE)
sprawdza sesję i role na platformie od nowa (odebranie dostępu działa natychmiast przy zapisie, najpóźniej po tym
czasie przy odczycie).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import threading
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from fastapi import HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.config import settings
from ..core.permissions import ACCOUNTANT, ADMIN, EMPLOYEE, MANAGER, OWNER
from ..core.tenancy import set_context
from .models import User, UserSession

SESSION_COOKIES = ("__Host-wyceny_session", "wyceny_session")
CSRF_COOKIES = ("__Host-wyceny_csrf", "wyceny_csrf")
CACHE_SECONDS = 5  # odebranie dostępu (rola, moduł) działa najpóźniej po tylu sekundach przy odczytach
TIMEOUT_SECONDS = 8
RETRIES = 2  # chwilowy błąd platformy (timeout, 5xx) – ponawiamy, zanim zwrócimy 503
# Rola na platformie → rola w Czasie pracy. Właściciel firmy = szef (OWNER).
FIRM_ROLE = {"owner": OWNER, "admin": ADMIN}
TIME_ROLE = {"admin": ADMIN, "manager": MANAGER, "employee": EMPLOYEE, "accountant": ACCOUNTANT}
NO_ACCESS = "Nie masz dostępu do modułu Czas pracy"
OTHER_FIRM = "To konto należy do innej firmy niż ten Czas pracy"
# Platforma odmawia (403), gdy konto musi najpierw coś dokończyć – zmienić hasło startowe albo włączyć
# weryfikację dwuetapową. To nie jest wygasła sesja: odesłanie na logowanie dałoby pętlę przekierowań.
ACCOUNT_SETUP = "Dokończ ustawienia konta Werkora (nowe hasło lub weryfikacja dwuetapowa), potem wróć do Czasu pracy"
UNUSABLE_PASSWORD = "!werkora"  # nie jest skrótem bcrypt – logowanie hasłem w Czasie pracy niemożliwe


@dataclass(frozen=True)
class PlatformIdentity:
    user_id: int
    email: str
    name: str
    tenant_id: str
    role: str  # rola w Czasie pracy (OWNER/ADMIN/…)
    tenant_name: str = ""


_cache: dict[str, tuple[float, PlatformIdentity | int]] = {}
_lock = threading.Lock()


def enabled() -> bool:
    return bool(settings.platform_url)


def _cookie(request: Request, names: tuple[str, ...]) -> tuple[str, str] | None:
    for n in names:
        v = request.cookies.get(n)
        if v:
            return n, v
    return None


def has_platform_cookie(request: Request) -> bool:
    return enabled() and _cookie(request, SESSION_COOKIES) is not None


def _fetch_once(cookie_name: str, cookie_value: str) -> tuple[int, dict | None]:
    req = urllib.request.Request(f"{settings.platform_url}/api/platform/me",
                                 headers={"Cookie": f"{cookie_name}={cookie_value}", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as r:  # noqa: S310 – adres z konfiguracji
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, None
    except (urllib.error.URLError, TimeoutError, ValueError):
        return 503, None


def fetch_me(cookie_name: str, cookie_value: str) -> tuple[int, dict | None]:
    """GET /api/platform/me na platformie z cookie sesji. Zwraca (status HTTP, treść).
    Błędy przejściowe (timeout, 429, 5xx) są ponawiane – pojedynczy zator nie wylogowuje ekranu (B3b)."""
    code, body = _fetch_once(cookie_name, cookie_value)
    for attempt in range(RETRIES):
        if code != 429 and code < 500:
            break
        time.sleep(0.3 * (attempt + 1))
        code, body = _fetch_once(cookie_name, cookie_value)
    return code, body


def identity_from(body: dict) -> PlatformIdentity | int:
    """Treść /api/platform/me → tożsamość w Czasie pracy albo kod błędu HTTP."""
    tenant = body.get("tenant") or {}
    tenant_id = str(tenant.get("id", "")).lower()
    # PLATFORM_TENANT_ID (opcjonalnie) zawęża instalację do jednej firmy, jak w kroku 3a
    if not tenant_id or (settings.platform_tenant_id and tenant_id != settings.platform_tenant_id):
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
                            tenant_id=tenant_id, role=role,
                            tenant_name=str(tenant.get("name") or "").strip())


def resolve(request: Request) -> PlatformIdentity:
    c = _cookie(request, SESSION_COOKIES)
    if c is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Zaloguj się")
    key = hashlib.sha256(f"{c[0]}={c[1]}".encode()).hexdigest()
    now = time.monotonic()
    with _lock:
        hit = _cache.get(key)
    # zapisy zawsze sprawdzają platformę na świeżo (1.4: odebrany dostęp nie może jeszcze pisać)
    if hit and now - hit[0] < CACHE_SECONDS and request.method in ("GET", "HEAD", "OPTIONS"):
        result = hit[1]
    else:
        code, body = fetch_me(*c)
        if code == 200 and body is not None:
            result = identity_from(body)
        elif code == 401:
            result = 401
        elif code == 403:
            result = 409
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
    if result == 409:
        raise HTTPException(status.HTTP_403_FORBIDDEN, ACCOUNT_SETUP)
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


def first_company(db: Session, ident: PlatformIdentity):
    """Pierwsze wejście szefa (albo administratora) firmy z platformy zakłada firmę w Czasie pracy –
    jak `python -m app.setup`, ale bez osobnego konta i hasła (logowanie należy do platformy)."""
    from ..core.audit import audit
    from ..leave.seed import ensure_leave_types
    from ..org.models import Company, CompanySettings
    from ..setup import default_schedule, ensure_globals

    if ident.role not in (OWNER, ADMIN):
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Czas pracy nie jest jeszcze uruchomiony – szef firmy musi wejść do niego pierwszy")
    ensure_globals(db)
    c = Company(name=ident.tenant_name or "Moja firma", tenant_id=uuid.UUID(ident.tenant_id))
    db.add(c)
    db.flush()
    set_context(db, company_id=c.id)  # RLS: dalsze wpisy należą do nowej firmy
    db.add(CompanySettings(company_id=c.id))
    db.add(default_schedule(c.id))
    ensure_leave_types(db, c.id)
    db.flush()
    audit(db, SimpleNamespace(company_id=c.id, id=None), "werkora_setup", "company", c.id, tenant=ident.tenant_id)
    return c


def local_user(db: Session, ident: PlatformIdentity) -> User:
    """Konto Czasu pracy dla tożsamości platformy (odnalezione albo założone); rola z platformy."""
    from ..core.audit import audit
    from ..org.models import Company

    set_context(db, tenant_id=ident.tenant_id)  # RLS: widać firmę Czasu pracy tej firmy Werkory
    company = db.scalar(select(Company).where(Company.tenant_id == uuid.UUID(ident.tenant_id)))
    if company is None and settings.platform_tenant_id:
        # instalacja z kroku 3a (jedna firma bez tenant_id) – przypisanie do skonfigurowanej firmy Werkory
        company = db.scalar(select(Company).where(Company.tenant_id.is_(None)).order_by(Company.id).limit(1))
        if company is not None:
            company.tenant_id = uuid.UUID(ident.tenant_id)
            db.flush()
    if company is None:
        company = first_company(db, ident)
    set_context(db, company_id=company.id)
    u = db.scalar(select(User).where(User.company_id == company.id, User.platform_user_id == ident.user_id))
    if u is None:
        u = db.scalar(select(User).where(User.company_id == company.id, func.lower(User.email) == ident.email))
    created = u is None
    if u is None:
        u = User(company_id=company.id, email=ident.email, name=ident.name or ident.email, role=ident.role,
                 password_hash=UNUSABLE_PASSWORD, must_change_password=False, active=True)
        db.add(u)
    changed = (created or u.platform_user_id != ident.user_id or u.role != ident.role or not u.active
               or bool(ident.name and u.name != ident.name))  # imię zmienione w Moim koncie Werkora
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
    _after_login(db, u)
    return u


LAST_LOGIN_REFRESH = timedelta(minutes=30)


def _after_login(db: Session, u: User) -> None:
    """Powiązanie konta z kartoteką po e-mailu (B8), „ostatnie logowanie” (B9), blokada po końcu współpracy (U5)."""
    from ..core.columns import now as _now
    from ..employees import service as emp
    from ..employees.models import Employee

    if u.employee_id is None:
        emp.auto_link_user(db, u)
    if u.employee_id is not None and u.role != OWNER:
        e = db.get(Employee, u.employee_id)
        if e is not None and e.cooperation_end is not None and e.cooperation_end < emp.today():
            db.rollback()
            raise HTTPException(status.HTTP_403_FORBIDDEN,
                                f"Współpraca zakończyła się {e.cooperation_end:%d.%m.%Y} – konto jest nieaktywne")
    if u.last_login_at is None or _now() - u.last_login_at > LAST_LOGIN_REFRESH:
        u.last_login_at = _now()
    db.commit()


def platform_session(request: Request, db: Session) -> UserSession:
    """Sesja przejściowa (bez zapisu w bazie) dla żądania uwierzytelnionego przez platformę."""
    ident = resolve(request)
    check_csrf(request)
    u = local_user(db, ident)
    now = datetime.now(UTC)
    return UserSession(id=None, token_hash="", csrf_token="", user_id=u.id, token_version=u.token_version or 0,
                       created_at=now, last_seen_at=now, expires_at=now + timedelta(minutes=5))
