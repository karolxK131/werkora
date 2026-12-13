"""Logowanie dwuskładnikowe (etap 7a, E7-07, decyzja J-2): konfiguracja TOTP, kody zapasowe, wymuszanie w firmie.

Szczegóły kryptografii: app/mfa.py. Wymuszanie (rola Właściciel/Administrator albo firma z require_mfa):
app/auth.py (current_user).
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .. import mfa
from ..auth import (
    LOGIN_WINDOW_S,
    TOO_MANY,
    audit,
    client_ip,
    current_session,
    current_user,
    default_tenant,
    end_sessions,
    login_blocked,
    memberships,
    owner,
    record_failed_login,
    verify_password,
)
from ..config import settings
from ..db import get_db
from ..models import AuditLog, Tenant, TenantMember, User, UserRecoveryCode, UserSession
from ..tenancy import all_tenants

router = APIRouter(prefix="/api/auth", tags=["auth"])
MFA_OFF = "Logowanie dwuskładnikowe jest wyłączone w tej instalacji (MFA_DISABLED=1)"
tenant_router = APIRouter(prefix="/api/tenant", tags=["auth"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _codes_left(db: Session, user_id: int) -> int:
    return db.scalar(select(func.count()).select_from(UserRecoveryCode).where(
        UserRecoveryCode.user_id == user_id, UserRecoveryCode.used_at.is_(None))) or 0


def _new_recovery_codes(db: Session, user: User) -> list[str]:
    db.execute(delete(UserRecoveryCode).where(UserRecoveryCode.user_id == user.id))
    codes = mfa.new_recovery_codes()
    for c in codes:
        db.add(UserRecoveryCode(user_id=user.id, code_hash=mfa.recovery_hash(c)))
    return [mfa.format_recovery(c) for c in codes]


def _check_code(db: Session, user: User, code: str | None, recovery_code: str | None) -> str | None:
    """Sprawdza kod TOTP albo zapasowy. Zwraca rodzaj ('totp' / 'recovery') albo None."""
    if code and user.totp_secret:
        step = mfa.verify_totp(mfa.decrypt_secret(user.totp_secret), code, user.totp_last_step)
        if step is not None:
            user.totp_last_step = step
            return "totp"
    if recovery_code:
        unused = db.scalars(select(UserRecoveryCode).where(UserRecoveryCode.user_id == user.id,
                                                           UserRecoveryCode.used_at.is_(None))).all()
        for rc in unused:
            if mfa.recovery_matches(recovery_code, rc.code_hash):
                rc.used_at = _now()
                return "recovery"
    return None


class CodeIn(BaseModel):
    code: str | None = Field(default=None, max_length=20)
    recovery_code: str | None = Field(default=None, max_length=30)


@router.post("/mfa/verify")
def verify(body: CodeIn, request: Request, response: Response, s: UserSession = Depends(current_session),
           user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Drugi krok logowania. Po poprawnym kodzie sesja „po haśle” jest usuwana i powstaje nowa (nowy token –
    ochrona przed przejęciem sesji sprzed uwierzytelnienia)."""
    from .auth import _session_response

    if s.mfa_ok:
        raise HTTPException(400, "Ta sesja jest już w pełni zalogowana")
    key, ip = f"mfa:{user.email}", client_ip(request)
    if login_blocked(db, key, ip):
        raise HTTPException(429, TOO_MANY, headers={"Retry-After": str(LOGIN_WINDOW_S)})
    kind = _check_code(db, user, body.code, body.recovery_code)
    if kind is None:
        audit(db, user, "mfa_failed", "user", user.id)
        db.commit()
        record_failed_login(db, key, ip)
        raise HTTPException(401, "Nieprawidłowy kod")
    db.delete(s)
    audit(db, user, "login", "user", user.id, mfa=kind)
    if kind == "recovery":
        audit(db, user, "mfa_recovery_code_used", "user", user.id, left=_codes_left(db, user.id) - 1)
    db.flush()
    out = _session_response(db, user, default_tenant(db, user), request, response)
    out["recovery_codes_left"] = _codes_left(db, user.id)
    return out


@router.get("/mfa")
def status(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"enabled": bool(user.totp_secret), "required": bool(getattr(user, "mfa_required", False)),
            "recovery_codes_left": _codes_left(db, user.id) if user.totp_secret else 0,
            "enabled_at": user.totp_enabled_at}


class PasswordIn(BaseModel):
    password: str = Field(max_length=200)


@router.post("/mfa/setup")
def setup(body: PasswordIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Początek konfiguracji: nowy sekret (jeszcze nieaktywny) do zeskanowania w aplikacji. Wymaga hasła."""
    if settings.mfa_disabled:
        raise HTTPException(409, MFA_OFF)
    if not verify_password(body.password, user.password_hash):
        raise HTTPException(400, "Błędne hasło")
    secret = mfa.new_secret()
    user.totp_pending_secret = mfa.encrypt_secret(secret)
    db.commit()
    uri = mfa.otpauth_uri(secret, user.email)
    return {"secret": secret, "otpauth_uri": uri, "qr": mfa.qr_svg_data_uri(uri)}


class EnableIn(BaseModel):
    code: str = Field(max_length=20)


@router.post("/mfa/enable")
def enable(body: EnableIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Potwierdzenie kodem z aplikacji – od teraz logowanie wymaga kodu. Zwraca kody zapasowe (jedyny raz)."""
    if not user.totp_pending_secret:
        raise HTTPException(400, "Najpierw rozpocznij konfigurację")
    key, ip = f"mfa:{user.email}", client_ip(request)
    if login_blocked(db, key, ip):
        raise HTTPException(429, TOO_MANY, headers={"Retry-After": str(LOGIN_WINDOW_S)})
    secret = mfa.decrypt_secret(user.totp_pending_secret)
    step = mfa.verify_totp(secret, body.code, None)
    if step is None:
        record_failed_login(db, key, ip)
        raise HTTPException(400, "Kod się nie zgadza – sprawdź czas w telefonie i spróbuj ponownie")
    user.totp_secret, user.totp_pending_secret = user.totp_pending_secret, None
    user.totp_enabled_at, user.totp_last_step = _now(), step
    codes = _new_recovery_codes(db, user)
    end_sessions(db, user.id, except_id=user.session_id)  # inne urządzenia logują się ponownie, już z kodem
    audit(db, user, "mfa_enabled", "user", user.id)
    db.commit()
    return {"enabled": True, "recovery_codes": codes}


class DisableIn(BaseModel):
    password: str = Field(max_length=200)
    code: str | None = Field(default=None, max_length=20)
    recovery_code: str | None = Field(default=None, max_length=30)


@router.post("/mfa/disable")
def disable(body: DisableIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not user.totp_secret:
        raise HTTPException(400, "Logowanie dwuskładnikowe nie jest włączone")
    if _required_anywhere(db, user):
        raise HTTPException(403, "Twoja rola w jednej z firm wymaga logowania dwuskładnikowego – nie można go "
                                 "wyłączyć")
    if not verify_password(body.password, user.password_hash) or _check_code(db, user, body.code,
                                                                              body.recovery_code) is None:
        db.rollback()
        raise HTTPException(400, "Błędne hasło lub kod")
    _clear(db, user)
    audit(db, user, "mfa_disabled", "user", user.id)
    db.commit()
    return {"enabled": False}


@router.post("/mfa/recovery-codes")
def regenerate(body: CodeIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Nowe kody zapasowe (stare przestają działać). Wymaga aktualnego kodu."""
    if not user.totp_secret:
        raise HTTPException(400, "Logowanie dwuskładnikowe nie jest włączone")
    if _check_code(db, user, body.code, body.recovery_code) is None:
        db.rollback()
        raise HTTPException(400, "Nieprawidłowy kod")
    codes = _new_recovery_codes(db, user)
    audit(db, user, "mfa_recovery_codes_regenerated", "user", user.id)
    db.commit()
    return {"recovery_codes": codes}


def _required_anywhere(db: Session, user: User) -> bool:
    from ..auth import mfa_required_for

    return any(mfa_required_for(m.role, m.tenant.require_mfa) for m in memberships(db, user))


def _clear(db: Session, user: User) -> None:
    user.totp_secret = user.totp_pending_secret = None
    user.totp_enabled_at = user.totp_last_step = None
    db.execute(delete(UserRecoveryCode).where(UserRecoveryCode.user_id == user.id))


def reset_mfa(db: Session, user: User) -> None:
    """Reset MFA (zgubiony telefon): wyłącza drugi składnik i kończy wszystkie sesje konta. Przy następnym
    logowaniu rola wymagająca MFA każe skonfigurować je od nowa."""
    _clear(db, user)
    user.token_version = (user.token_version or 0) + 1
    end_sessions(db, user.id)


@router.get("/logins")
def recent_logins(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Ostatnie zdarzenia logowania konta (E7-04a) – udane i nieudane, z adresem i przeglądarką."""
    actions = ("login", "login_failed", "login_password_ok", "mfa_failed", "mfa_enabled", "mfa_disabled",
               "mfa_reset", "mfa_recovery_code_used", "change_password", "logout_all")
    # Zdarzenia konta są zapisywane bez firmy (tenant_id NULL) – jawny warunek zamiast filtra firmy;
    # w PostgreSQL RLS i tak pokazuje wtedy tylko wiersze bez firmy.
    with all_tenants(db):
        rows = db.scalars(select(AuditLog).where(AuditLog.tenant_id.is_(None), AuditLog.user_id == user.id,
                                                 AuditLog.entity == "user",
                                                 AuditLog.entity_id == user.id, AuditLog.action.in_(actions))
                          .order_by(AuditLog.id.desc()).limit(30)).all()
        return [{"ts": r.ts, "action": r.action, "ip": r.ip, "user_agent": r.user_agent} for r in rows]


# ---------------- ustawienia firmy i reset przez Właściciela ----------------

class SecurityIn(BaseModel):
    require_mfa: bool


@tenant_router.get("/security")
def get_security(user: User = Depends(owner), db: Session = Depends(get_db)):
    t = db.get(Tenant, user.tenant_id)
    members = db.execute(select(User, TenantMember).join(TenantMember, TenantMember.user_id == User.id)
                         .where(TenantMember.tenant_id == user.tenant_id, TenantMember.active.is_(True))).all()
    return {"require_mfa": t.require_mfa,
            "members": [{"user_id": u.id, "name": u.name, "role": m.role, "mfa_enabled": bool(u.totp_secret)}
                        for u, m in members]}


@tenant_router.put("/security")
def put_security(body: SecurityIn, user: User = Depends(owner), db: Session = Depends(get_db)):
    t = db.get(Tenant, user.tenant_id)
    if t.require_mfa != body.require_mfa:
        t.require_mfa = body.require_mfa
        audit(db, user, "tenant_require_mfa", "tenant", None, value=body.require_mfa)
        db.commit()
    return {"require_mfa": t.require_mfa}


@tenant_router.post("/members/{uid}/mfa-reset")
def owner_reset(uid: int, user: User = Depends(owner), db: Session = Depends(get_db)):
    """Właściciel resetuje MFA członka firmy (zgubiony telefon). Tylko gdy konto nie należy do innej firmy –
    inaczej właściciel jednej firmy osłabiałby zabezpieczenie konta w cudzej firmie (wtedy: operator)."""
    m = db.scalar(select(TenantMember).where(TenantMember.tenant_id == user.tenant_id, TenantMember.user_id == uid))
    if m is None:
        raise HTTPException(404, "Nie znaleziono")
    if uid == user.id:
        raise HTTPException(400, "Własnego MFA nie resetujesz tutaj – użyj kodu zapasowego albo poproś operatora")
    others = db.scalar(select(TenantMember.id).where(TenantMember.user_id == uid,
                                                     TenantMember.tenant_id != user.tenant_id).limit(1))
    if others is not None:
        raise HTTPException(409, "Konto należy też do innej firmy – reset wykonuje operator "
                                 "(python -m app.passwords mfa-reset)")
    target = db.get(User, uid)
    reset_mfa(db, target)
    audit(db, user, "mfa_reset", "user", uid)
    db.commit()
    return {"ok": True}
