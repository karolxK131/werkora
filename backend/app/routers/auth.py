from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import (
    KNOWN_DEFAULT_PASSWORDS,
    LEGACY_ROLE,
    ROLE_FROM_LEGACY,
    admin,
    audit,
    create_token,
    current_user,
    default_tenant,
    memberships,
    hash_password,
    password_problem,
    verify_password,
)
from ..config import FIRST_LOGIN_FILE
from ..db import get_db
from ..models import Tenant, TenantMember, User
from ..util import get_or_404, to_dict

router = APIRouter(prefix="/api/auth", tags=["auth"])
session_router = APIRouter(prefix="/api/session", tags=["auth"])


def user_out(u: User, member: TenantMember | None = None) -> dict:
    d = to_dict(u, exclude=("password_hash", "token_version", "role"))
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
    return d


def remove_first_login_file(email: str) -> None:
    """Hasło startowe przestaje działać po zmianie – usuwamy też plik, w którym je zapisano."""
    f = FIRST_LOGIN_FILE
    try:
        if f.is_file() and email.lower() in f.read_text(encoding="utf-8").lower():
            f.unlink()
    except OSError:
        pass


def _token_response(db: Session, u: User, tenant_id) -> dict:
    u.tenant_id = tenant_id
    m = next((m for m in memberships(db, u) if m.tenant_id == tenant_id), None)
    u.tenant_role = m.role if m else None
    return {"access_token": create_token(u, tenant_id), "token_type": "bearer", "user": me_out(db, u)}


@router.post("/login")
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    u = db.scalar(select(User).where(User.email == form.username.strip().lower()))
    if not u or not u.active or not verify_password(form.password, u.password_hash):
        raise HTTPException(401, "Nieprawidłowy e-mail lub hasło")
    if form.password in KNOWN_DEFAULT_PASSWORDS and not u.must_change_password:
        u.must_change_password = True
        audit(db, u, "force_password_change", "user", u.id, reason="known_default_password")
    audit(db, u, "login", "user", u.id)
    db.commit()
    return _token_response(db, u, default_tenant(db, u))


@router.get("/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return me_out(db, user)


class TenantSwitch(BaseModel):
    tenant_id: str


@session_router.post("/tenant")
def switch_tenant(body: TenantSwitch, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Zmiana aktywnej firmy: tylko na firmę, do której konto ma aktywne członkostwo."""
    target = next((m for m in memberships(db, user) if str(m.tenant_id) == body.tenant_id.strip().lower()), None)
    if target is None:
        raise HTTPException(404, "Nie znaleziono firmy")
    return _token_response(db, user, target.tenant_id)


class PasswordChange(BaseModel):
    old_password: str
    new_password: str


@router.post("/change-password")
def change_password(body: PasswordChange, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not verify_password(body.old_password, user.password_hash):
        raise HTTPException(400, "Błędne obecne hasło")
    if body.new_password == body.old_password:
        raise HTTPException(400, "Nowe hasło musi różnić się od obecnego")
    if problem := password_problem(body.new_password):
        raise HTTPException(400, problem)
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.token_version = (user.token_version or 0) + 1  # wylogowuje inne sesje tego konta
    remove_first_login_file(user.email)
    audit(db, user, "change_password", "user", user.id)
    db.commit()
    return {"ok": True, **_token_response(db, user, user.tenant_id or default_tenant(db, user))}


class UserIn(BaseModel):
    email: str
    name: str
    role: str = Field(pattern="^(admin|estimator|viewer)$")
    password: str | None = Field(default=None, min_length=8)
    active: bool = True


def _members(db: Session, tenant_id):
    return db.execute(select(User, TenantMember).join(TenantMember, TenantMember.user_id == User.id)
                      .where(TenantMember.tenant_id == tenant_id).order_by(User.name)).all()


@router.get("/users")
def list_users(me: User = Depends(current_user), db: Session = Depends(get_db)):
    """Konta z członkostwem w aktywnej firmie."""
    return [user_out(u, m) for u, m in _members(db, me.tenant_id)]


@router.post("/users")
def create_user(body: UserIn, me: User = Depends(admin), db: Session = Depends(get_db)):
    if not body.password:
        raise HTTPException(422, "Hasło jest wymagane")
    if problem := password_problem(body.password):
        raise HTTPException(422, problem)
    email = body.email.strip().lower()
    if db.scalar(select(User).where(User.email == email)):
        # Dołączenie istniejącego konta do kolejnej firmy = zaproszenie (etap 4); nie zmieniamy cudzego hasła.
        raise HTTPException(409, "Użytkownik z tym adresem już istnieje")
    u = User(email=email, name=body.name, role=body.role, active=True,
             password_hash=hash_password(body.password), must_change_password=True)
    db.add(u)
    db.flush()
    m = TenantMember(tenant_id=me.tenant_id, user_id=u.id, role=ROLE_FROM_LEGACY[body.role], active=body.active)
    db.add(m)
    db.flush()
    audit(db, me, "create", "user", u.id, email=email, role=m.role)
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
        new_role = "owner"  # przekazanie własności – etap 4; rola Owner nie jest zmieniana z tego formularza
    if u.id == me.id and (LEGACY_ROLE[new_role] != "admin" or not body.active):
        raise HTTPException(400, "Nie możesz odebrać sobie uprawnień administratora")
    if (m.active and not body.active) or m.role != new_role:
        u.token_version = (u.token_version or 0) + 1  # dezaktywacja / zmiana roli kończy sesje
    m.role, m.active = new_role, body.active
    u.name = body.name
    if body.password:
        others = db.scalar(select(TenantMember.id).where(TenantMember.user_id == uid,
                                                         TenantMember.tenant_id != me.tenant_id).limit(1))
        if others is not None:
            raise HTTPException(409, "Konto należy też do innej firmy – reset hasła tylko przez właściciela "
                                     "konta (etap 4)")
        if problem := password_problem(body.password):
            raise HTTPException(422, problem)
        u.password_hash = hash_password(body.password)
        u.must_change_password = u.id != me.id
        u.token_version = (u.token_version or 0) + 1
    audit(db, me, "update", "user", u.id, role=m.role, active=m.active)
    db.commit()
    return user_out(u, m)
