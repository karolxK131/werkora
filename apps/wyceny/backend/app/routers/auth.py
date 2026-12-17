from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import AfterValidator, BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import (
    KNOWN_DEFAULT_PASSWORDS,
    LEGACY_ROLE,
    ROLE_FROM_LEGACY,
    LOGIN_WINDOW_S,
    TOO_MANY,
    admin,
    owner,
    audit,
    clear_session_cookies,
    client_ip,
    login_blocked,
    record_failed_login,
    create_session,
    current_session,
    current_user,
    end_sessions,
    set_session_cookies,
    default_tenant,
    memberships,
    mfa_required_for,
    hash_password,
    password_problem,
    verify_password,
)
from .. import limits as L
from ..config import FIRST_LOGIN_FILE, settings
from ..db import get_db
from ..models import Tenant, TenantMember, User, UserSession
from ..util import get_or_404, to_dict

router = APIRouter(prefix="/api/auth", tags=["auth"])
session_router = APIRouter(prefix="/api/session", tags=["auth"])


SECRET_FIELDS = ("password_hash", "token_version", "role", "totp_secret", "totp_pending_secret", "totp_last_step")


def user_out(u: User, member: TenantMember | None = None) -> dict:
    d = to_dict(u, exclude=SECRET_FIELDS)
    d["mfa_enabled"] = bool(u.totp_secret)
    role = member.role if member else getattr(u, "tenant_role", None)
    d["tenant_role"] = role
    d["role"] = LEGACY_ROLE.get(role) if role else None  # poziom uprawnień używany przez interfejs
    if member is not None:
        d["active"] = bool(u.active and member.active)
    return d


def me_out(db: Session, u: User) -> dict:
    d = user_out(u)
    d["tenant_id"] = str(u.tenant_id) if getattr(u, "tenant_id", None) else None
    d["tenants"] = [{"id": str(m.tenant_id), "name": m.tenant.name, "role": m.role} for m in memberships(db, u)]
    d["mfa_required"] = bool(getattr(u, "mfa_required", False))
    d["mfa_setup_required"] = d["mfa_required"] and not u.totp_secret
    d["mfa_available"] = not settings.mfa_disabled  # Werkora: MFA_DISABLED=1 ukrywa całe logowanie dwuskładnikowe
    return d


def remove_first_login_file(email: str) -> None:
    """Hasło startowe przestaje działać po zmianie – usuwamy też plik, w którym je zapisano."""
    f = FIRST_LOGIN_FILE
    try:
        if f.is_file() and email.lower() in f.read_text(encoding="utf-8").lower():
            f.unlink()
    except OSError:
        pass


def _session_response(db: Session, u: User, tenant_id, request: Request, response: Response,
                      session: UserSession | None = None) -> dict:
    """Nowa sesja (albo zmiana firmy w istniejącej) + cookie. Token w treści – tylko APP_ENV=test."""
    token = None
    if session is None:
        token, session = create_session(db, u, tenant_id, request)
        set_session_cookies(response, token, session)
    else:
        session.tenant_id = tenant_id
    db.commit()
    u.tenant_id = tenant_id
    m = next((m for m in memberships(db, u) if m.tenant_id == tenant_id), None)
    u.tenant_role = m.role if m else None
    u.mfa_required = mfa_required_for(m.role, m.tenant.require_mfa) if m else False
    out = {"user": me_out(db, u), "csrf_token": session.csrf_token}
    if token and settings.app_env == "test":
        out.update(access_token=token, token_type="bearer")
    return out


_DUMMY_HASH: str | None = None


def _dummy_hash() -> str:
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password("nieistniejace-konto-" + "x" * 12)
    return _DUMMY_HASH


@router.post("/login")
def login(request: Request, response: Response, form: OAuth2PasswordRequestForm = Depends(),
          db: Session = Depends(get_db)):
    email, ip = form.username.strip().lower(), client_ip(request)
    if login_blocked(db, email, ip):
        raise HTTPException(429, TOO_MANY, headers={"Retry-After": str(LOGIN_WINDOW_S)})
    u = db.scalar(select(User).where(User.email == email))
    # 1.8: czas odpowiedzi nie zdradza, czy konto istnieje – przy braku konta porównujemy hasło z sztucznym hashem
    pw_ok = verify_password(form.password, u.password_hash if u else _dummy_hash())
    if not u or not u.active or u.deleted_at or not pw_ok:
        record_failed_login(db, email, ip)
        if u is not None:  # E7-04a: nieudana próba widoczna dla właściciela konta („Ostatnie logowania”)
            audit(db, u, "login_failed", "user", u.id)
            db.commit()
        raise HTTPException(401, "Nieprawidłowy e-mail lub hasło")
    if form.password in KNOWN_DEFAULT_PASSWORDS and not u.must_change_password:
        u.must_change_password = True
        audit(db, u, "force_password_change", "user", u.id, reason="known_default_password")
    if u.totp_secret and not settings.mfa_disabled:
        # E7-07: hasło poprawne, ale dostęp dopiero po kodzie – krótka sesja bez dostępu do danych
        token, s = create_session(db, u, None, request, mfa_ok=False)
        set_session_cookies(response, token, s)
        audit(db, u, "login_password_ok", "user", u.id)
        db.commit()
        out = {"mfa_required": True, "csrf_token": s.csrf_token}
        if settings.app_env == "test":
            out.update(access_token=token, token_type="bearer")
        return out
    audit(db, u, "login", "user", u.id)
    db.commit()
    return _session_response(db, u, default_tenant(db, u), request, response)


@router.post("/logout")
def logout(response: Response, s: UserSession = Depends(current_session), db: Session = Depends(get_db)):
    """Wylogowanie: sesja usunięta w bazie (token przestaje działać także poza tą przeglądarką)."""
    db.delete(s)
    db.commit()
    clear_session_cookies(response)
    return {"ok": True}


@router.post("/logout-all")
def logout_all(response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Wylogowanie ze wszystkich urządzeń (np. po zgubieniu telefonu)."""
    n = end_sessions(db, user.id)
    audit(db, user, "logout_all", "user", user.id, sessions=n)
    db.commit()
    clear_session_cookies(response)
    return {"ok": True, "ended": n}


class EndSessionIn(BaseModel):
    password: str = Field(max_length=300)


@router.get("/sessions")
def my_sessions(s: UserSession = Depends(current_session), user: User = Depends(current_user),
                db: Session = Depends(get_db)):
    """ASVS 7.5.2: aktywne sesje własnego konta (urządzenia), bez tokenów."""
    rows = db.scalars(select(UserSession).where(UserSession.user_id == user.id, UserSession.mfa_ok.is_(True))
                      .order_by(UserSession.last_seen_at.desc())).all()
    return [{"id": r.id, "created_at": r.created_at, "last_seen_at": r.last_seen_at, "user_agent": r.user_agent,
             "current": r.id == s.id} for r in rows]


def _check_password_or_fail(db: Session, user: User, password: str, request: Request, message: str) -> None:
    """Ponowne podanie hasła przy zalogowanej sesji – ten sam limit błędnych prób co przy logowaniu,
    żeby skradziona sesja nie służyła do zgadywania hasła."""
    ip = client_ip(request)
    if login_blocked(db, user.email, ip):
        raise HTTPException(429, "Zbyt wiele błędnych prób hasła. Spróbuj ponownie za kilka minut.")
    if not verify_password(password, user.password_hash):
        record_failed_login(db, user.email, ip)
        raise HTTPException(400, message)


@router.post("/sessions/{sid}/end")
def end_session(sid: int, body: EndSessionIn, request: Request, s: UserSession = Depends(current_session),
                user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Zakończenie wybranej sesji własnego konta – po ponownym podaniu hasła (ASVS 7.5.2)."""
    target = db.scalar(select(UserSession).where(UserSession.id == sid, UserSession.user_id == user.id))
    if target is None:
        raise HTTPException(404, "Nie znaleziono sesji")
    _check_password_or_fail(db, user, body.password, request, "Błędne hasło")
    if target.id == s.id:
        raise HTTPException(400, "To jest bieżąca sesja – użyj „Wyloguj”")
    db.delete(target)
    audit(db, user, "session_ended", "user", user.id, session=sid)
    db.commit()
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return me_out(db, user)


class MyNameIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)


@router.patch("/me")
def update_my_name(body: MyNameIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Własne imię i nazwisko (Moje konto) – widoczne we wszystkich modułach Werkora."""
    name = body.name.strip()
    if not name:
        raise HTTPException(422, "Podaj imię i nazwisko")
    u = db.get(User, user.id)
    u.name = name
    audit(db, user, "update", "user", user.id, field="name")
    db.commit()
    user.name = name
    return me_out(db, user)


class TenantSwitch(BaseModel):
    tenant_id: str


@session_router.post("/tenant")
def switch_tenant(body: TenantSwitch, request: Request, response: Response, user: User = Depends(current_user),
                  s: UserSession = Depends(current_session), db: Session = Depends(get_db)):
    """Zmiana aktywnej firmy w bieżącej sesji: tylko na firmę, do której konto ma aktywne członkostwo."""
    target = next((m for m in memberships(db, user) if str(m.tenant_id) == body.tenant_id.strip().lower()), None)
    if target is None:
        raise HTTPException(404, "Nie znaleziono firmy")
    return _session_response(db, user, target.tenant_id, request, response, session=s)


class PasswordChange(BaseModel):
    old_password: str
    new_password: str


@router.post("/change-password")
def change_password(body: PasswordChange, request: Request, response: Response, user: User = Depends(current_user),
                    db: Session = Depends(get_db)):
    _check_password_or_fail(db, user, body.old_password, request, "Błędne obecne hasło")
    if body.new_password == body.old_password:
        raise HTTPException(400, "Nowe hasło musi różnić się od obecnego")
    if problem := password_problem(body.new_password, user.email):
        raise HTTPException(400, problem)
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.token_version = (user.token_version or 0) + 1
    end_sessions(db, user.id)  # wylogowuje wszystkie sesje konta; ta przeglądarka dostaje nową
    remove_first_login_file(user.email)
    audit(db, user, "change_password", "user", user.id)
    db.commit()
    return {"ok": True, **_session_response(db, user, user.tenant_id or default_tenant(db, user), request, response)}


class UserIn(BaseModel):
    email: Annotated[str, AfterValidator(L.check_email), Field(min_length=3, json_schema_extra={"format": "email"})]  # poprawny adres e-mail (1.5)
    name: str
    role: str = Field(pattern="^(admin|estimator|viewer|none|monter)$")  # none: bez Wycen; monter: tylko raport z budowy
    password: str | None = Field(default=None, min_length=8)
    active: bool = True


def _members(db: Session, tenant_id):
    return db.execute(select(User, TenantMember).join(TenantMember, TenantMember.user_id == User.id)
                      .where(TenantMember.tenant_id == tenant_id).order_by(User.name)).all()


@router.get("/users")
def list_users(me: User = Depends(current_user), db: Session = Depends(get_db)):
    """Konta z członkostwem w aktywnej firmie."""
    return [user_out(u, m) for u, m in _members(db, me.tenant_id)]


def add_member(db: Session, me: User, email: str, name: str, role: str, password: str,
               active: bool = True) -> tuple[User, TenantMember]:
    """Nowe konto z członkostwem w firmie administratora (bez commit – wywołujący zapisuje całość)."""
    if not name.strip():
        raise HTTPException(422, "Podaj imię i nazwisko")
    if problem := password_problem(password, email):
        raise HTTPException(422, problem)
    email = email.strip().lower()
    if db.scalar(select(User).where(User.email == email)):
        # Dołączenie istniejącego konta do kolejnej firmy = zaproszenie (etap 4); nie zmieniamy cudzego hasła.
        raise HTTPException(409, "Użytkownik z tym adresem już istnieje")
    u = User(email=email, name=name.strip(), role=role, active=True,
             password_hash=hash_password(password), must_change_password=True)
    db.add(u)
    db.flush()
    m = TenantMember(tenant_id=me.tenant_id, user_id=u.id, role=ROLE_FROM_LEGACY[role], active=active)
    db.add(m)
    db.flush()
    audit(db, me, "create", "user", u.id, email=email, role=m.role)
    return u, m


@router.post("/users")
def create_user(body: UserIn, me: User = Depends(admin), db: Session = Depends(get_db)):
    if not body.password:
        raise HTTPException(422, "Hasło jest wymagane")
    u, m = add_member(db, me, body.email, body.name, body.role, body.password, body.active)
    db.commit()
    return user_out(u, m)


@router.put("/users/{uid}")
def update_user(uid: int, body: UserIn, me: User = Depends(admin), db: Session = Depends(get_db)):
    m = db.scalar(select(TenantMember).where(TenantMember.tenant_id == me.tenant_id, TenantMember.user_id == uid))
    if m is None:
        raise HTTPException(404, "Nie znaleziono")  # konto spoza firmy wygląda jak nieistniejące
    u = db.get(User, uid)
    new_role = ROLE_FROM_LEGACY[body.role]
    if m.role == "owner" and new_role != "owner":
        new_role = "owner"  # rola właściciela zmienia się tylko przez przekazanie firmy (/api/tenant/transfer-owner)
    if m.role == "owner" and not body.active:
        raise HTTPException(403, "Właściciela firmy nie można dezaktywować – najpierw przekaż firmę innej osobie")
    if u.id == me.id and (LEGACY_ROLE[new_role] != "admin" or not body.active):
        raise HTTPException(400, "Nie możesz odebrać sobie uprawnień administratora")
    if (m.active and not body.active) or m.role != new_role:
        # E4-06: zmiana roli / dezaktywacja kończy sesje tej osoby w TEJ firmie (w innych firmach pracuje dalej);
        # uprawnienia i tak są czytane z członkostwa przy każdym żądaniu.
        end_sessions(db, u.id, tenant_id=me.tenant_id)
    m.role, m.active = new_role, body.active
    u.name = body.name
    if body.password and m.role == "owner" and u.id != me.id:
        # hasło właściciela zmienia tylko on sam – inaczej administrator mógłby przejąć konto szefa
        raise HTTPException(403, "Hasło właściciela firmy może zmienić tylko on sam")
    if body.password:
        others = db.scalar(select(TenantMember.id).where(TenantMember.user_id == uid,
                                                         TenantMember.tenant_id != me.tenant_id).limit(1))
        if others is not None:
            raise HTTPException(409, "Konto należy też do innej firmy – hasło zmienia sam użytkownik (reset e-mailem "
                                     "w etapie 4b) albo operator poleceniem python -m app.passwords")
        if problem := password_problem(body.password, u.email):
            raise HTTPException(422, problem)
        u.password_hash = hash_password(body.password)
        u.must_change_password = u.id != me.id
        u.token_version = (u.token_version or 0) + 1
    audit(db, me, "update", "user", u.id, role=m.role, active=m.active)
    db.commit()
    return user_out(u, m)


@router.delete("/users/{uid}")
def remove_member(uid: int, me: User = Depends(admin), db: Session = Depends(get_db)):
    """Odebranie dostępu do firmy (E4-06): usuwa członkostwo i sesje w tej firmie. Konto zostaje
    (może należeć do innych firm); jego dane w dzienniku zdarzeń pozostają."""
    m = db.scalar(select(TenantMember).where(TenantMember.tenant_id == me.tenant_id, TenantMember.user_id == uid))
    if m is None:
        raise HTTPException(404, "Nie znaleziono")
    if m.role == "owner":
        raise HTTPException(403, "Właściciela nie można usunąć z firmy – najpierw przekaż firmę innej osobie")
    if uid == me.id:
        raise HTTPException(400, "Nie możesz usunąć siebie z firmy")
    n = end_sessions(db, uid, tenant_id=me.tenant_id)
    db.delete(m)
    db.flush()
    u = db.get(User, uid)
    if u is not None and db.scalar(select(TenantMember.id).where(TenantMember.user_id == uid).limit(1)) is None:
        # 1.7: konto bez żadnej firmy nie może się logować i nie blokuje adresu e-mail – dezaktywujemy je
        # i zwalniamy e-mail (dane w dzienniku zdarzeń zostają przy tym samym identyfikatorze konta)
        end_sessions(db, uid)
        u.active = False
        u.email = f"usuniete-{u.id}@usuniete.invalid"
    audit(db, me, "remove_member", "user", uid, role=m.role, sessions=n)
    db.commit()
    return {"ok": True}


tenant_router = APIRouter(prefix="/api/tenant", tags=["auth"])


class OwnerTransfer(BaseModel):
    user_id: int


@tenant_router.post("/transfer-owner")
def transfer_owner(body: OwnerTransfer, me: User = Depends(owner), db: Session = Depends(get_db)):
    """Przekazanie firmy (E4-06): wskazany aktywny członek zostaje właścicielem, dotychczasowy – administratorem.
    W firmie jest zawsze dokładnie jeden właściciel."""
    target = db.scalar(select(TenantMember).where(TenantMember.tenant_id == me.tenant_id,
                                                  TenantMember.user_id == body.user_id))
    if target is None or not target.active:
        raise HTTPException(404, "Nie znaleziono aktywnego członka firmy")
    if target.user_id == me.id:
        raise HTTPException(400, "Jesteś już właścicielem tej firmy")
    current = db.scalar(select(TenantMember).where(TenantMember.tenant_id == me.tenant_id,
                                                   TenantMember.user_id == me.id))
    target.role, current.role = "owner", "admin"
    end_sessions(db, target.user_id, tenant_id=me.tenant_id)  # nowa rola od następnego logowania
    audit(db, me, "transfer_owner", "tenant", None, new_owner=target.user_id)
    db.commit()
    return {"ok": True, "owner_id": target.user_id}
