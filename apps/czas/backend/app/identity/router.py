from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from ..core.audit import audit
from ..core.config import settings
from ..core.db import get_db
from ..core.permissions import permissions_of
from ..core.security import (
    LOGIN_WINDOW_S,
    TOO_MANY,
    clear_failed_logins,
    clear_session_cookies,
    client_ip,
    create_session,
    current_session,
    current_user,
    end_sessions,
    login_blocked,
    record_failed_login,
    require,
    set_session_cookies,
)
from ..org.models import Company
from . import platform, service
from .models import User, UserSession
from .schemas import (
    LoginIn,
    MeOut,
    PasswordChangeIn,
    UserCreatedOut,
    UserCreateIn,
    UserOut,
    UserUpdateIn,
)

router = APIRouter(prefix="/api/v1", tags=["konta"])


def me_out(db: Session, u: User) -> MeOut:
    company = db.get(Company, u.company_id)
    return MeOut(**UserOut.model_validate(u).model_dump(), permissions=permissions_of(u.role),
                 company_name=company.name if company else "",
                 werkora=u.platform_user_id is not None and platform.enabled())


def _start_session(db: Session, u: User, request: Request, response: Response) -> dict:
    token, s = create_session(db, u, request)
    set_session_cookies(response, token, s)
    db.commit()
    out = {"user": me_out(db, u).model_dump(mode="json"), "csrf_token": s.csrf_token}
    if settings.app_env == "test":
        out["access_token"] = token  # tylko testy (Bearer); przeglądarka używa cookie HttpOnly
    return out


@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    email, ip = body.email.strip().lower(), client_ip(request)
    if login_blocked(db, email, ip):
        raise HTTPException(429, TOO_MANY, headers={"Retry-After": str(LOGIN_WINDOW_S)})
    u = service.check_login(db, email, body.password)
    if u is None:
        record_failed_login(db, email, ip)
        raise HTTPException(401, "Nieprawidłowy e-mail lub hasło")
    clear_failed_logins(db, email)
    audit(db, u, "login", "user", u.id)
    return _start_session(db, u, request, response)


@router.post("/auth/logout")
def logout(response: Response, s: UserSession = Depends(current_session), db: Session = Depends(get_db)):
    if s.id is None:  # Werkora: sesja platformy – wylogowanie na platformie (POST /api/auth/logout)
        return {"ok": True, "werkora": True}
    db.delete(s)
    db.commit()
    clear_session_cookies(response)
    return {"ok": True}


@router.post("/auth/logout-all")
def logout_all(response: Response, user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    n = end_sessions(db, user.id)
    audit(db, user, "logout_all", "user", user.id, sessions=n)
    db.commit()
    clear_session_cookies(response)
    return {"ok": True, "ended": n}


@router.post("/auth/change-password")
def change_password(body: PasswordChangeIn, request: Request, response: Response,
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.platform_user_id is not None and platform.enabled():
        raise HTTPException(400, "Hasło do konta Werkora zmieniasz w ustawieniach konta Werkora")
    service.change_password(db, user, body.current_password, body.new_password)
    return _start_session(db, user, request, response)  # wszystkie sesje zakończone, ta dostaje nową


@router.get("/me", response_model=MeOut)
def me(user: User = Depends(require("authenticated")), db: Session = Depends(get_db)):
    return me_out(db, user)


@router.get("/users", response_model=list[UserOut])
def list_users(user: User = Depends(require("user.manage")), db: Session = Depends(get_db)):
    return service.list_users(db, user.company_id)


@router.post("/users", response_model=UserCreatedOut, status_code=201)
def create_user(body: UserCreateIn, user: User = Depends(require("user.manage")), db: Session = Depends(get_db)):
    u, pw = service.create_user(db, user, body.email, body.name, body.role)
    db.commit()
    return UserCreatedOut(user=UserOut.model_validate(u), initial_password=pw)


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserUpdateIn, user: User = Depends(require("user.manage")),
                db: Session = Depends(get_db)):
    target = service.get_user(db, user.company_id, user_id)
    service.update_user(db, user, target, body.name, body.role, body.active)
    db.commit()
    return target


@router.post("/users/{user_id}/reset-password")
def reset_password(user_id: int, user: User = Depends(require("user.manage")), db: Session = Depends(get_db)):
    target = service.get_user(db, user.company_id, user_id)
    pw = service.reset_password(db, user, target)
    db.commit()
    return {"initial_password": pw}


@router.post("/users/{user_id}/transfer-owner")
def transfer_owner(user_id: int, user: User = Depends(require("owner")), db: Session = Depends(get_db)):
    target = service.get_user(db, user.company_id, user_id)
    service.transfer_owner(db, user, target)
    db.commit()
    return {"ok": True}
