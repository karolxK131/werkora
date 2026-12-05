"""Logika kont: logowanie, zmiana hasła, zarządzanie użytkownikami firmy."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.audit import audit
from ..core.columns import now
from ..core.permissions import ASSIGNABLE_ROLES, OWNER
from ..core.security import end_sessions, generate_password, hash_password, password_problem, verify_password
from .models import User


def find_login_user(db: Session, email: str) -> User | None:
    # Jedna firma (ADR-02): e-mail jest unikalny w instalacji. Przy wielu firmach – wybór firmy po logowaniu.
    return db.scalar(select(User).where(User.email == email).order_by(User.id).limit(1))


def check_login(db: Session, email: str, password: str) -> User | None:
    u = find_login_user(db, email)
    if u is None or not u.active or not verify_password(password, u.password_hash):
        return None
    u.last_login_at = now()
    return u


def change_password(db: Session, user: User, current: str, new: str) -> None:
    if not verify_password(current, user.password_hash):
        raise HTTPException(400, "Błędne obecne hasło")
    if new == current:
        raise HTTPException(400, "Nowe hasło musi różnić się od obecnego")
    if problem := password_problem(new, user.email):
        raise HTTPException(422, problem)
    user.password_hash = hash_password(new)
    user.must_change_password = False
    user.token_version = (user.token_version or 0) + 1
    end_sessions(db, user.id)
    audit(db, user, "change_password", "user", user.id)


def list_users(db: Session, company_id: int) -> list[User]:
    return list(db.scalars(select(User).where(User.company_id == company_id).order_by(User.name)))


def get_user(db: Session, company_id: int, user_id: int) -> User:
    u = db.get(User, user_id)
    if u is None or u.company_id != company_id:
        raise HTTPException(404, "Nie znaleziono użytkownika")
    return u


def _check_assignable(actor: User, role: str) -> None:
    if role not in ASSIGNABLE_ROLES.get(actor.role, frozenset()):
        raise HTTPException(403, "Nie możesz nadać tej roli")


def create_user(db: Session, actor: User, email: str, name: str, role: str) -> tuple[User, str]:
    _check_assignable(actor, role)
    email = email.strip().lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "Użytkownik z tym adresem już istnieje")
    pw = generate_password()
    u = User(company_id=actor.company_id, email=email, name=name.strip(), role=role,
             password_hash=hash_password(pw), must_change_password=True, active=True)
    db.add(u)
    db.flush()
    audit(db, actor, "create", "user", u.id, role=role)
    return u, pw


def update_user(db: Session, actor: User, target: User, name: str | None, role: str | None,
                active: bool | None) -> User:
    if target.role == OWNER and (role not in (None, OWNER) or active is False):
        raise HTTPException(409, "Szefa (OWNER) nie można dezaktywować ani zmienić mu roli – "
                                 "najpierw przekaż rolę szefa innej osobie")
    if target.role == OWNER and actor.role != OWNER:
        raise HTTPException(403, "Tylko szef może zmieniać swoje konto")
    changes = {}
    if name is not None and name.strip() != target.name:
        changes["name"] = [target.name, name.strip()]
        target.name = name.strip()
    if role is not None and role != target.role:
        _check_assignable(actor, role)
        changes["role"] = [target.role, role]
        target.role = role
    if active is not None and active != target.active:
        if target.id == actor.id and not active:
            raise HTTPException(409, "Nie możesz dezaktywować własnego konta")
        changes["active"] = [target.active, active]
        target.active = active
    if "role" in changes or changes.get("active") == [True, False]:
        target.token_version = (target.token_version or 0) + 1  # nowe uprawnienia od następnego logowania
        end_sessions(db, target.id)
    if changes:
        audit(db, actor, "update", "user", target.id, **changes)
    return target


def reset_password(db: Session, actor: User, target: User) -> str:
    if target.role == OWNER and actor.role != OWNER:
        raise HTTPException(403, "Tylko szef może zresetować swoje hasło")
    pw = generate_password()
    target.password_hash = hash_password(pw)
    target.must_change_password = True
    target.token_version = (target.token_version or 0) + 1
    end_sessions(db, target.id)
    audit(db, actor, "reset_password", "user", target.id)
    return pw


def transfer_owner(db: Session, actor: User, target: User) -> None:
    if target.id == actor.id:
        raise HTTPException(409, "Już jesteś szefem")
    if not target.active:
        raise HTTPException(409, "Konto docelowe jest nieaktywne")
    actor.role = "ADMIN"
    db.flush()  # najpierw zdejmujemy rolę (indeks: jeden OWNER w firmie)
    target.role = OWNER
    for u in (target, actor):
        u.token_version = (u.token_version or 0) + 1
    end_sessions(db, target.id)
    audit(db, actor, "transfer_owner", "user", target.id)
