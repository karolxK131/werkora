from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import (
    KNOWN_DEFAULT_PASSWORDS,
    admin,
    audit,
    create_token,
    current_user,
    hash_password,
    password_problem,
    verify_password,
)
from ..config import FIRST_LOGIN_FILE
from ..db import get_db
from ..models import User
from ..util import get_or_404, to_dict

router = APIRouter(prefix="/api/auth", tags=["auth"])


def user_out(u: User) -> dict:
    return to_dict(u, exclude=("password_hash", "token_version"))


def remove_first_login_file(email: str) -> None:
    """Hasło startowe przestaje działać po zmianie – usuwamy też plik, w którym je zapisano."""
    f = FIRST_LOGIN_FILE
    try:
        if f.is_file() and email.lower() in f.read_text(encoding="utf-8").lower():
            f.unlink()
    except OSError:
        pass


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
    return {"access_token": create_token(u), "token_type": "bearer", "user": user_out(u)}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return user_out(user)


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
    return {"ok": True, "access_token": create_token(user), "token_type": "bearer", "user": user_out(user)}


class UserIn(BaseModel):
    email: str
    name: str
    role: str = Field(pattern="^(admin|estimator|viewer)$")
    password: str | None = Field(default=None, min_length=8)
    active: bool = True


@router.get("/users")
def list_users(_: User = Depends(current_user), db: Session = Depends(get_db)):
    return [user_out(u) for u in db.scalars(select(User).order_by(User.name))]


@router.post("/users")
def create_user(body: UserIn, me: User = Depends(admin), db: Session = Depends(get_db)):
    if not body.password:
        raise HTTPException(422, "Hasło jest wymagane")
    if problem := password_problem(body.password):
        raise HTTPException(422, problem)
    email = body.email.strip().lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "Użytkownik z tym adresem już istnieje")
    u = User(email=email, name=body.name, role=body.role, active=body.active,
             password_hash=hash_password(body.password), must_change_password=True)
    db.add(u)
    db.flush()
    audit(db, me, "create", "user", u.id, email=email, role=body.role)
    db.commit()
    return user_out(u)


@router.put("/users/{uid}")
def update_user(uid: int, body: UserIn, me: User = Depends(admin), db: Session = Depends(get_db)):
    u = get_or_404(db, User, uid)
    if u.id == me.id and (body.role != "admin" or not body.active):
        raise HTTPException(400, "Nie możesz odebrać sobie uprawnień administratora")
    if u.active and not body.active or u.role != body.role:
        u.token_version = (u.token_version or 0) + 1  # dezaktywacja / zmiana roli kończy sesje
    u.name, u.role, u.active = body.name, body.role, body.active
    if body.password:
        if problem := password_problem(body.password):
            raise HTTPException(422, problem)
        u.password_hash = hash_password(body.password)
        u.must_change_password = u.id != me.id
        u.token_version = (u.token_version or 0) + 1
    audit(db, me, "update", "user", u.id, role=body.role, active=body.active)
    db.commit()
    return user_out(u)
