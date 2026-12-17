"""Werkora – wspólna platforma modułów (krok 2 planu scalenia).

Jedno konto i jedna sesja dla modułów Wyceny (ESTIMATE), Czas pracy (TIME) i Projektowanie (PROJECTS).

* Firma ma dostęp do modułu, gdy ma aktywny wpis w ``tenant_modules`` (licencja; dziś włącza go operator
  poleceniem ``python -m app.platform``, później sklep Werkora przez API licencji).
* Użytkownik widzi moduł, gdy firma go ma ORAZ użytkownik ma w nim rolę: właściciel i administrator firmy –
  zawsze; Wyceny – rola estimator/employee z ``tenant_members``; Czas pracy i Projektowanie – wpis
  w ``member_module_roles``.
* ``module_gate`` pilnuje tras Wycen: firma bez modułu ESTIMATE albo członek bez roli w Wycenach (``member``)
  dostaje 403, zanim wykona się kod trasy. Trasy konta, sesji, firmy i platformy działają zawsze.
"""

from __future__ import annotations

import argparse
import sys
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .auth import admin, audit, current_user, memberships
from .db import get_db
from .models import (
    MODULE_ROLES,
    MODULES,
    MemberModuleRole,
    Tenant,
    TenantMember,
    TenantModule,
    User,
    UserSession,
)

MODULE_INFO = {
    "TIME": {"name": "Czas pracy", "path": "/czas/", "color": "#1D4ED8"},
    "ESTIMATE": {"name": "Wyceny", "path": "/", "color": "#B45309"},
    "PROJECTS": {"name": "Projektowanie", "path": "/plan/", "color": "#166534"},
}
MODULE_ORDER = ("TIME", "ESTIMATE", "PROJECTS")  # kolejność w przełączniku u góry ekranu
FULL_ACCESS = ("owner", "admin")
ESTIMATE_ROLES = ("estimator", "employee", "monter")  # monter (D-W6): tylko raport z budowy
# Trasy wspólne dla wszystkich modułów – działają niezależnie od licencji Wycen
PLATFORM_PREFIXES = ("/api/auth/", "/api/session/", "/api/tenant/", "/api/platform/")
NO_ESTIMATE_MODULE = "Firma nie ma aktywnego modułu Wyceny"
NO_ESTIMATE_ROLE = "Nie masz dostępu do modułu Wyceny"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def active_modules(db: Session) -> set[str]:
    """Moduły aktywnej firmy (kontekst firmy musi być ustawiony – app.tenancy)."""
    now = _now()
    out = set()
    for m in db.scalars(select(TenantModule).where(TenantModule.active.is_(True))):
        vu = m.valid_until
        if vu is not None and vu.tzinfo is None:
            vu = vu.replace(tzinfo=timezone.utc)
        if vu is None or vu > now:
            out.add(m.module)
    return out


def user_module_roles(db: Session, user: User, tenant_role: str | None, modules: set[str]) -> dict[str, str]:
    """Rola użytkownika w każdym module, który firma ma i do którego użytkownik ma dostęp."""
    roles: dict[str, str] = {}
    if tenant_role is None:
        return roles
    extra = {r.module: r.role for r in db.scalars(select(MemberModuleRole).where(MemberModuleRole.user_id == user.id))}
    for code in modules:
        if tenant_role in FULL_ACCESS:
            roles[code] = tenant_role
        elif code == "ESTIMATE":
            if tenant_role in ESTIMATE_ROLES:
                roles[code] = tenant_role
        elif code in extra:
            roles[code] = extra[code]
    return roles


def module_gate(request: Request, db: Session, tenant_role: str) -> None:
    """Trasy Wycen: wymagają modułu ESTIMATE w firmie i roli w Wycenach (wywoływane z auth.current_user)."""
    path = request.url.path
    if not path.startswith("/api/") or path.startswith(PLATFORM_PREFIXES):
        return
    if "ESTIMATE" not in active_modules(db):
        raise HTTPException(status.HTTP_403_FORBIDDEN, NO_ESTIMATE_MODULE)
    if tenant_role not in FULL_ACCESS + ESTIMATE_ROLES:
        raise HTTPException(status.HTTP_403_FORBIDDEN, NO_ESTIMATE_ROLE)


def modules_out(roles: dict[str, str]) -> list[dict]:
    return [{"code": c, **MODULE_INFO[c], "role": roles[c]} for c in MODULE_ORDER if c in roles]


# ---------------- API ----------------

router = APIRouter(prefix="/api/platform", tags=["platform"])


@router.get("/me")
def platform_me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Konto, aktywna firma i moduły widoczne w przełączniku u góry ekranu."""
    tenant = None
    roles: dict[str, str] = {}
    if getattr(user, "tenant_id", None):
        t = db.get(Tenant, user.tenant_id)
        tenant = {"id": str(t.id), "name": t.name, "role": user.tenant_role}
        roles = user_module_roles(db, user, user.tenant_role, active_modules(db))
    return {
        "user": {"id": user.id, "name": user.name, "email": user.email},
        "tenant": tenant,
        "tenants": [{"id": str(m.tenant_id), "name": m.tenant.name, "role": m.role} for m in memberships(db, user)],
        "modules": modules_out(roles),
    }


@router.get("/members")
def platform_members(me: User = Depends(admin), db: Session = Depends(get_db)):
    """Członkowie firmy z rolami we wszystkich modułach (zarządzanie dostępem – właściciel i administrator)."""
    mods = active_modules(db)
    rows = db.execute(select(TenantMember, User).join(User, User.id == TenantMember.user_id)
                      .where(TenantMember.tenant_id == me.tenant_id).order_by(User.name)).all()
    seen = dict(db.execute(select(UserSession.user_id, func.max(UserSession.last_seen_at))
                           .where(UserSession.user_id.in_([u.id for _, u in rows] or [0]))
                           .group_by(UserSession.user_id)).all())
    out = []
    for m, u in rows:
        out.append({"user_id": u.id, "name": u.name, "email": u.email, "tenant_role": m.role,
                    "active": bool(m.active and u.active),
                    # hasło startowe niezmienione = osoba jeszcze się nie zalogowała
                    "pending": bool(u.must_change_password), "last_seen_at": seen.get(u.id),
                    "modules": user_module_roles(db, u, m.role, mods)})
    return {"modules": [c for c in MODULE_ORDER if c in mods], "module_roles": MODULE_ROLES, "members": out}


class NewMemberIn(BaseModel):
    email: str = Field(min_length=3, max_length=200)
    name: str = Field(min_length=1, max_length=200)
    # rola w firmie / Wycenach jak w /api/auth/users: admin, estimator, viewer (Pracownik), monter, none (bez Wycen)
    role: str = Field(pattern="^(admin|estimator|viewer|none|monter)$")
    password: str | None = None  # puste = hasło startowe generowane i pokazywane raz
    modules: dict[str, str | None] = {}


@router.post("/members", status_code=201)
def add_member_with_modules(body: NewMemberIn, me: User = Depends(admin), db: Session = Depends(get_db)):
    """Nowa osoba w firmie razem z rolami we wszystkich modułach – jeden formularz, jedna transakcja."""
    from . import limits as L
    from .routers.auth import add_member
    from .seed import generate_password

    try:
        email = L.check_email(body.email)
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    mods = active_modules(db)
    for module, role in body.modules.items():
        if module not in MODULE_ROLES:
            raise HTTPException(400, "Rolę w module można nadać tylko dla TIME i PROJECTS")
        if role is not None and role not in MODULE_ROLES[module]:
            raise HTTPException(400, f"Rola musi być jedną z {MODULE_ROLES[module]}")
        if role is not None and module not in mods:
            raise HTTPException(400, "Firma nie ma tego modułu")
    generated = not body.password
    password = body.password or generate_password()
    u, m = add_member(db, me, email, body.name, body.role, password)
    if m.role not in FULL_ACCESS:
        for module, role in body.modules.items():
            if role is not None:
                db.add(MemberModuleRole(user_id=u.id, module=module, role=role))
                audit(db, me, "module_role", "user", u.id, module=module, role=role)
    db.commit()
    return {"user_id": u.id, "name": u.name, "email": u.email, "tenant_role": m.role,
            "modules": user_module_roles(db, u, m.role, mods),
            "initial_password": password if generated else None}


class ModuleRoleIn(BaseModel):
    module: str
    role: str | None = None


@router.put("/members/{uid}/modules")
def set_member_module_role(uid: int, body: ModuleRoleIn, me: User = Depends(admin), db: Session = Depends(get_db)):
    """Nadaje albo odbiera rolę w module Czas pracy / Projektowanie (rolę w Wycenach zmienia /api/auth/users)."""
    member = db.scalar(select(TenantMember).where(TenantMember.tenant_id == me.tenant_id,
                                                  TenantMember.user_id == uid))
    if member is None:
        raise HTTPException(404, "Nie ma takiego członka firmy")
    module = body.module
    if module not in MODULE_ROLES:
        raise HTTPException(400, "Rolę w module można nadać tylko dla TIME i PROJECTS")
    if body.role is not None and body.role not in MODULE_ROLES[module]:
        raise HTTPException(400, f"Rola musi być jedną z {MODULE_ROLES[module]}")
    if module not in active_modules(db):
        raise HTTPException(400, "Firma nie ma tego modułu")
    row = db.scalar(select(MemberModuleRole).where(MemberModuleRole.user_id == uid,
                                                   MemberModuleRole.module == module))
    if body.role is None:
        if row is not None:
            db.delete(row)
    elif row is None:
        db.add(MemberModuleRole(user_id=uid, module=module, role=body.role))
    else:
        row.role = body.role
    audit(db, me, "module_role", "user", uid, module=module, role=body.role)
    db.commit()
    return {"user_id": uid, "module": module, "role": body.role}


# ---------------- operator: licencje modułów (do czasu integracji ze sklepem) ----------------


def set_module(db: Session, tenant_id, module: str, active: bool, valid_until: datetime | None = None) -> TenantModule:
    from .tenancy import use_tenant

    if module not in MODULES:
        raise ValueError(f"Moduł musi być jednym z {MODULES}")
    tid = uuid.UUID(str(tenant_id))
    if db.get(Tenant, tid) is None:
        raise ValueError("Nie ma takiej firmy")
    with use_tenant(db, tid):
        m = db.scalar(select(TenantModule).where(TenantModule.module == module))
        if m is None:
            m = TenantModule(module=module, active=active, valid_until=valid_until)
            db.add(m)
        else:
            m.active, m.valid_until = active, valid_until
        db.flush()
    return m


def main(argv: list[str] | None = None) -> int:
    from .db import SessionLocal
    from .tenancy import use_tenant

    ap = argparse.ArgumentParser(prog="python -m app.platform", description="Moduły firm Werkora (operator)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("enable", "disable"):
        p = sub.add_parser(name)
        p.add_argument("--tenant", required=True)
        p.add_argument("--module", required=True, choices=MODULES)
        if name == "enable":
            p.add_argument("--until", help="data końca dostępu RRRR-MM-DD (puste = bez końca)")
    ls = sub.add_parser("list")
    ls.add_argument("--tenant", required=True)
    sub.add_parser("firms", help="firmy z identyfikatorami (UUID do PLATFORM_TENANT_ID Czasu pracy)")
    a = ap.parse_args(argv)
    with SessionLocal() as db:
        try:
            if a.cmd == "firms":
                for t in db.scalars(select(Tenant).order_by(Tenant.created_at)):
                    print(f"{t.id}  {t.name}")
                return 0
            if a.cmd == "list":
                with use_tenant(db, uuid.UUID(a.tenant)):
                    for m in db.scalars(select(TenantModule).order_by(TenantModule.module)):
                        print(f"{m.module}: {'aktywny' if m.active else 'wyłączony'}"
                              + (f" do {m.valid_until:%Y-%m-%d}" if m.valid_until else ""))
                return 0
            until = None
            if a.cmd == "enable" and a.until:
                until = datetime.strptime(a.until, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            set_module(db, a.tenant, a.module, a.cmd == "enable", until)
            db.commit()
            print(f"{a.module}: {'włączony' if a.cmd == 'enable' else 'wyłączony'}")
            return 0
        except ValueError as e:
            print(f"BŁĄD: {e}", file=sys.stderr)
            return 2


if __name__ == "__main__":
    raise SystemExit(main())
