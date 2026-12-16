"""Logowanie (sesje po stronie serwera, etap 4a E4-01) i kontrola dostępu oparta na rolach.

Przeglądarka: cookie ``wyceny_session`` (HttpOnly, SameSite=Lax, Secure w produkcji) z losowym tokenem;
w bazie tylko skrót SHA-256 (``user_sessions``). Operacje zmieniające dane wymagają nagłówka
``X-CSRF-Token`` zgodnego z tokenem CSRF sesji (cookie ``wyceny_csrf`` czytane przez interfejs).
Nagłówek ``Authorization: Bearer <token sesji>`` jest przyjmowany dla klientów spoza przeglądarki
(bez CSRF – nie jest wysyłany automatycznie); token w treści odpowiedzi logowania wydawany jest tylko
w środowisku testowym (APP_ENV=test).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import base64
import hashlib
import hmac
import secrets

import bcrypt
from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import AuditLog, LoginAttempt, Tenant, TenantMember, User, UserSession
from .tenancy import set_tenant

TOKEN_HOURS = settings.token_hours
# ASVS 3.3.1/3.3.3: w produkcji (HTTPS) prefiks __Host- – przeglądarka przyjmie cookie tylko z flagą Secure,
# ścieżką / i bez domeny, więc subdomena nie może go podmienić. Lokalnie (Windows, HTTP) nazwy bez prefiksu.
def cookie_names() -> tuple[str, str]:
    """(cookie sesji, cookie CSRF) – z prefiksem __Host- w produkcji."""
    p = "__Host-" if settings.is_production else ""
    return f"{p}wyceny_session", f"{p}wyceny_csrf"

SESSION_IDLE_MINUTES = settings.session_idle_minutes
CSRF_HEADER = "X-CSRF-Token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

# Hasła, które były publicznie zapisane w skryptach lub dokumentacji (E1-05). Logowanie takim hasłem
# wymusza jego zmianę; nie można też ustawić ich jako nowego hasła.
KNOWN_DEFAULT_PASSWORDS = {"Admin12345"}
MIN_PASSWORD_LEN = 12  # U-5 (etap 4a): nowe i zmieniane hasła; dotychczasowe działają do zmiany
MAX_PASSWORD_LEN = 256  # ASVS 6.2.9: co najmniej 64 znaki dozwolone; górna granica chroni przed nadużyciem


def _common_passwords() -> frozenset[str]:
    from pathlib import Path

    f = Path(__file__).parent / "data" / "common_passwords.txt"
    return frozenset(line.strip().lower() for line in f.read_text(encoding="utf-8").splitlines()
                     if line.strip() and not line.startswith("#"))


COMMON_PASSWORDS = _common_passwords()


def _context_words() -> frozenset[str]:
    from pathlib import Path

    f = Path(__file__).parent / "data" / "context_words.txt"
    return frozenset(line.strip().lower() for line in f.read_text(encoding="utf-8").splitlines()
                     if line.strip() and not line.startswith("#"))


CONTEXT_WORDS = _context_words()
# Ścieżki dostępne, gdy konto ma wymuszoną zmianę hasła.
PASSWORD_CHANGE_PATHS = {"/api/auth/me", "/api/auth/change-password", "/api/auth/logout", "/api/auth/logout-all"}
PASSWORD_CHANGE_REQUIRED = "Wymagana zmiana hasła przed dalszą pracą"


def password_problem(pw: str, email: str | None = None) -> str | None:
    if len(pw) < MIN_PASSWORD_LEN:
        return f"Hasło musi mieć co najmniej {MIN_PASSWORD_LEN} znaków"
    if len(pw) > MAX_PASSWORD_LEN:
        return f"Hasło może mieć najwyżej {MAX_PASSWORD_LEN} znaków"
    if pw in KNOWN_DEFAULT_PASSWORDS:
        return "To hasło jest publicznie znane – wybierz inne"
    if pw.lower() in COMMON_PASSWORDS or len(set(pw)) < 4:
        return "To hasło jest zbyt popularne lub przewidywalne – wybierz inne"
    if "".join(ch for ch in pw.lower() if ch.isalpha()) in CONTEXT_WORDS:
        return "Hasło nie może składać się z nazwy aplikacji lub branży z cyframi – wybierz inne"
    if email and len(local := email.split("@")[0].lower()) >= 4 and local in pw.lower():
        return "Hasło nie może zawierać nazwy konta z adresu e-mail"
    if pw.isdigit() or pw.isalpha():
        return "Hasło musi zawierać litery i cyfry lub znaki specjalne"
    return None


# ASVS 6.2.8/6.2.9: bcrypt bierze tylko 72 bajty (bcrypt 5 zgłasza wyjątek dla dłuższych – hasło 64 znaków
# z polskimi literami potrafi je przekroczyć). Nowe skróty: bcrypt(base64(SHA-256(hasło))) z prefiksem –
# całe hasło ma znaczenie, bez obcinania. Dotychczasowe skróty bcrypt (≤ 72 bajty) działają dalej.
_PREHASH = "bcrypt-sha256$"


def _prehash(pw: str) -> bytes:
    return base64.b64encode(hashlib.sha256(pw.encode()).digest())


def hash_password(pw: str) -> str:
    return _PREHASH + bcrypt.hashpw(_prehash(pw), bcrypt.gensalt()).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        if hashed.startswith(_PREHASH):
            return bcrypt.checkpw(_prehash(pw), hashed[len(_PREHASH):].encode())
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except ValueError:
        return False


# Rola w firmie (etap 3) → dotychczasowe poziomy uprawnień. Pełny model ról (Owner, Employee bez kosztów)
# – etap 4 (EMPLOYEE_ROLE_SECURITY_SPEC.md).
LEGACY_ROLE = {"owner": "admin", "admin": "admin", "estimator": "estimator", "employee": "viewer", "member": "none",
               "monter": "viewer"}
ROLE_FROM_LEGACY = {"admin": "admin", "estimator": "estimator", "viewer": "employee", "none": "member",
                    "monter": "monter"}


def memberships(db: Session, user: User) -> list[TenantMember]:
    return list(db.scalars(select(TenantMember).join(Tenant).where(
        TenantMember.user_id == user.id, TenantMember.active.is_(True), Tenant.status == "active")
        .order_by(TenantMember.id)))


def default_tenant(db: Session, user: User):
    ms = memberships(db, user)
    return ms[0].tenant_id if ms else None


# ---------------- limit prób logowania (E4-03a) ----------------

LOGIN_LIMIT_ACCOUNT = 5   # nieudanych prób na konto w oknie
LOGIN_LIMIT_IP = 20       # nieudanych prób z jednego adresu w oknie
LOGIN_WINDOW_S = 60
TOO_MANY = "Zbyt wiele nieudanych prób logowania. Spróbuj ponownie za minutę."


def _key(kind: str, value: str) -> str:
    return hmac.new(settings.secret_key.encode(), f"{kind}:{value}".encode(), hashlib.sha256).hexdigest()


def client_ip(request: Request) -> str:
    """Adres klienta z połączenia. Za odwrotnym proxy uvicorn musi działać z --proxy-headers
    i --forwarded-allow-ips (etap 6), inaczej wszyscy mieliby adres proxy."""
    return request.client.host if request.client else "?"


def login_blocked(db: Session, email: str, ip: str) -> bool:
    """Ta sama odpowiedź dla istniejącego i nieistniejącego konta (nie ujawnia, czy konto istnieje)."""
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


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


MFA_PENDING_MINUTES = 10  # sesja po haśle, przed kodem drugiego składnika


def create_session(db: Session, user: User, tenant_id, request: Request | None = None,
                   mfa_ok: bool = True) -> tuple[str, UserSession]:
    """Nowa sesja: zwraca (token jawny – tylko do cookie, sesja). W bazie zostaje skrót tokenu.
    mfa_ok=False: hasło poprawne, sesja czeka na kod MFA – krótka i bez dostępu do danych."""
    token = secrets.token_urlsafe(32)
    db.execute(delete(UserSession).where(UserSession.expires_at < _now()))  # sprzątanie wygasłych
    ttl = timedelta(hours=TOKEN_HOURS) if mfa_ok else timedelta(minutes=MFA_PENDING_MINUTES)
    s = UserSession(token_hash=_hash(token), csrf_token=secrets.token_urlsafe(24), user_id=user.id,
                    tenant_id=tenant_id, token_version=user.token_version or 0,
                    expires_at=_now() + ttl, mfa_ok=mfa_ok,
                    user_agent=(request.headers.get("user-agent", "") if request else "")[:200])
    db.add(s)
    db.flush()
    return token, s


def set_session_cookies(response: Response, token: str, s: UserSession) -> None:
    max_age = TOKEN_HOURS * 3600
    secure = settings.is_production
    SESSION_COOKIE, CSRF_COOKIE = cookie_names()
    response.set_cookie(SESSION_COOKIE, token, max_age=max_age, httponly=True, samesite="lax", secure=secure, path="/")
    response.set_cookie(CSRF_COOKIE, s.csrf_token, max_age=max_age, httponly=False, samesite="lax", secure=secure,
                        path="/")


def clear_session_cookies(response: Response) -> None:
    for name in cookie_names():
        response.delete_cookie(name, path="/", secure=settings.is_production)
    # ASVS 14.3.1: przeglądarka czyści pamięć podręczną i cookie tej witryny (motyw w localStorage zostaje)
    response.headers["Clear-Site-Data"] = '"cache", "cookies"'


def end_sessions(db: Session, user_id: int, tenant_id=None, except_id: int | None = None) -> int:
    """Usuwa sesje konta (opcjonalnie tylko w danej firmie, z pominięciem bieżącej)."""
    stmt = delete(UserSession).where(UserSession.user_id == user_id)
    if tenant_id is not None:
        stmt = stmt.where(UserSession.tenant_id == tenant_id)
    if except_id is not None:
        stmt = stmt.where(UserSession.id != except_id)
    return db.execute(stmt).rowcount or 0


def _token_from(request: Request) -> tuple[str | None, bool]:
    """(token, czy z cookie). Nagłówek Bearer ma pierwszeństwo (klienci spoza przeglądarki, testy)."""
    h = request.headers.get("authorization", "")
    if h.lower().startswith("bearer "):
        return h[7:].strip(), False
    return request.cookies.get(cookie_names()[0]), True


def current_session(request: Request, db: Session = Depends(get_db)) -> UserSession:
    token, from_cookie = _token_from(request)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Zaloguj się", headers={"WWW-Authenticate": "Bearer"})
    s = db.scalar(select(UserSession).where(UserSession.token_hash == _hash(token)))
    if s is None or s.expires_at <= _now():
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sesja wygasła – zaloguj się ponownie")
    # ASVS 7.3.1: limit bezczynności (last_seen_at odświeżany co 5 min, więc dokładność ±5 min)
    if SESSION_IDLE_MINUTES and (_now() - s.last_seen_at).total_seconds() > SESSION_IDLE_MINUTES * 60:
        db.delete(s)
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sesja wygasła po okresie bezczynności – zaloguj się ponownie")
    if from_cookie and request.method not in SAFE_METHODS:
        sent = request.headers.get(CSRF_HEADER, "")
        if not sent or not hmac.compare_digest(sent, s.csrf_token):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Brak lub błędny token CSRF – odśwież stronę")
    if (_now() - s.last_seen_at).total_seconds() > 300:
        s.last_seen_at = _now()
        db.commit()
    return s


def current_user(request: Request, s: UserSession = Depends(current_session), db: Session = Depends(get_db)) -> User:
    user = db.get(User, s.user_id)
    if user is None or not user.active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Nieaktywne konto")
    if s.token_version != (user.token_version or 0):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sesja unieważniona (zmiana hasła lub uprawnień) – "
                                                          "zaloguj się ponownie")
    user.session_id = s.id
    db.info["user_id"] = user.id  # autor zmian w historii ustawień (app/settings_history.py)
    if not s.mfa_ok:  # hasło poprawne, brak kodu drugiego składnika – tylko podanie kodu albo wylogowanie
        if request.url.path not in MFA_PENDING_PATHS:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, MFA_CODE_REQUIRED)
        return user
    if user.must_change_password and request.url.path not in PASSWORD_CHANGE_PATHS:
        raise HTTPException(status.HTTP_403_FORBIDDEN, PASSWORD_CHANGE_REQUIRED)
    # Aktywna firma: z sesji, sprawdzana z członkostwem przy KAŻDYM żądaniu (odebranie dostępu działa od razu)
    user.tenant_id, user.tenant_role, user.role_level = None, None, None
    user.mfa_required = False
    tid = s.tenant_id
    if tid:
        m = db.scalar(select(TenantMember).join(Tenant).where(
            TenantMember.user_id == user.id, TenantMember.tenant_id == tid,
            TenantMember.active.is_(True), Tenant.status == "active"))
        if m is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Brak dostępu do tej firmy – zaloguj się ponownie")
        user.tenant_id, user.tenant_role, user.role_level = m.tenant_id, m.role, LEGACY_ROLE[m.role]
        user.mfa_required = mfa_required_for(m.role, m.tenant.require_mfa)
        if user.mfa_required and not user.totp_secret and request.url.path not in MFA_SETUP_PATHS:
            raise HTTPException(status.HTTP_403_FORBIDDEN, MFA_SETUP_REQUIRED)
        set_tenant(db, m.tenant_id)
        from .platform import module_gate  # Werkora: licencja i rola w module Wyceny (krok 2)

        module_gate(request, db, m.role)
        if m.role == "employee":
            _employee_gate(request)
        elif m.role == "monter":
            _employee_gate(request, monter=True)
    elif request.url.path not in TENANTLESS_PATHS:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Konto nie należy do żadnej aktywnej firmy")
    return user


TENANTLESS_PATHS = PASSWORD_CHANGE_PATHS | {"/api/session/tenant", "/api/auth/logout", "/api/auth/logout-all",
                                            "/api/auth/mfa", "/api/auth/mfa/setup", "/api/auth/mfa/enable",
                                            "/api/auth/mfa/disable", "/api/auth/mfa/recovery-codes",
                                            "/api/auth/logins", "/api/auth/sessions", "/api/tenant/deletions",
                                            "/api/tenant/deletion/cancel", "/api/auth/account/delete"}

# ---------------- drugi składnik (E7-07, J-2) ----------------

MFA_ROLES = ("owner", "admin")  # role, które zawsze wymagają MFA
MFA_CODE_REQUIRED = "Podaj kod z aplikacji uwierzytelniającej"
MFA_SETUP_REQUIRED = "Twoja rola wymaga logowania dwuskładnikowego – skonfiguruj je, aby kontynuować"
# Sesja po haśle, przed kodem: tylko podanie kodu i wylogowanie.
MFA_PENDING_PATHS = {"/api/auth/mfa/verify", "/api/auth/logout"}
# Konto bez skonfigurowanego MFA, którego rola go wymaga: tylko konfiguracja MFA, konto i wylogowanie.
MFA_SETUP_PATHS = PASSWORD_CHANGE_PATHS | {"/api/auth/mfa", "/api/auth/mfa/setup", "/api/auth/mfa/enable",
                                           "/api/session/tenant"}


def mfa_required_for(role: str | None, tenant_requires: bool) -> bool:
    if settings.mfa_disabled or not settings.mfa_enforce or role is None:
        return False
    return role in MFA_ROLES or bool(tenant_requires)


EDITOR_ROLES = ("admin", "estimator")  # poziomy (role_level) – zgodność z kodem sprzed etapu 4


def _employee_gate(request: Request, monter: bool = False) -> None:
    """Employee: tylko trasy z permissions.EMPLOYEE_ROUTES (domyślnie odmowa, przed kodem trasy).
    Monter (D-W6): jeszcze węższa lista permissions.MONTER_ROUTES – raport z budowy i konto.
    Lista dozwolonych pól odpowiedzi trafia do request.state – stosuje ją warstwa pośrednia w main.py."""
    from .permissions import EMPLOYEE_ROUTES, MONTER_ROUTES

    routes = MONTER_ROUTES if monter else EMPLOYEE_ROUTES
    route = request.scope.get("route")
    key = (request.method, getattr(route, "path", request.url.path))
    if key not in routes:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Rola montera ma dostęp tylko do raportu z budowy" if monter
                            else "Rola pracownika ma dostęp tylko do podglądu bez kosztów")
    request.state.employee_view = routes[key]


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
    from .request_context import meta

    ip, ua = meta()  # E7-04a: adres i przeglądarka z bieżącego żądania (puste poza żądaniem)
    db.add(AuditLog(user_id=user.id if user else None, action=action, entity=entity, entity_id=entity_id,
                    project_id=project_id, detail=detail, ip=ip, user_agent=ua))
