"""Logowanie (JWT) i kontrola dostępu oparta na rolach."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import AuditLog, User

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


def create_token(user: User) -> str:
    exp = datetime.now(timezone.utc) + timedelta(hours=TOKEN_HOURS)
    return jwt.encode({"sub": str(user.id), "role": user.role, "tv": user.token_version or 0, "exp": exp},
                      SECRET_KEY, algorithm=ALGO)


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
    return user


EDITOR_ROLES = ("admin", "estimator")


def editor(user: User = Depends(current_user)) -> User:
    if user.role not in EDITOR_ROLES:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Brak uprawnień do edycji")
    return user


def admin(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Wymagane uprawnienia administratora")
    return user


def audit(db: Session, user: User | None, action: str, entity: str, entity_id: int | None = None,
          project_id: int | None = None, **detail) -> None:
    db.add(AuditLog(user_id=user.id if user else None, action=action, entity=entity, entity_id=entity_id,
                    project_id=project_id, detail=detail))
