"""Dane firmy i konta (etap 7a): pełny eksport firmy, wniosek o usunięcie firmy z karencją (E7-04c, J-4),
usunięcie własnego konta (E7-04d)."""
from __future__ import annotations

import io
import json
import zipfile
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import (
    audit,
    clear_session_cookies,
    current_user,
    end_sessions,
    owner,
    verify_password,
)
from ..db import get_db
from ..models import Document, Tenant, TenantMember, User
from ..purge import GRACE_DAYS

tenant_router = APIRouter(prefix="/api/tenant", tags=["auth"])
account_router = APIRouter(prefix="/api/auth", tags=["auth"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


@tenant_router.get("/export")
def export_tenant(user: User = Depends(owner), db: Session = Depends(get_db)):
    """Pełny eksport firmy (prawo do przenoszenia; przed rezygnacją z usługi): JSON + wszystkie pliki ofert."""
    from ..services.documents import read
    from .offers import tenant_export_json

    data = tenant_export_json(db)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("dane-firmy.json", json.dumps(data, ensure_ascii=False, indent=1))
        for d in db.scalars(select(Document).order_by(Document.id)):
            z.writestr(f"dokumenty/{d.kind}/{d.id}-{d.filename or 'plik.pdf'}", read(d))
    audit(db, user, "tenant_export", "tenant", None)
    db.commit()
    name = f"wyceny-firma-{datetime.now().date().isoformat()}.zip"
    return StreamingResponse(io.BytesIO(buf.getvalue()), media_type="application/zip",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})


class DeletionIn(BaseModel):
    confirm_name: str = Field(max_length=300)
    password: str = Field(max_length=200)


@tenant_router.post("/deletion")
def request_deletion(body: DeletionIn, response: Response, user: User = Depends(owner), db: Session = Depends(get_db)):
    """Wniosek o usunięcie firmy: dostęp wszystkich członków blokowany od razu, po {GRACE_DAYS} dniach operator
    usuwa dane (python -m app.tenants purge-due). Do tego czasu Właściciel może wniosek cofnąć."""
    t = db.get(Tenant, user.tenant_id)
    if body.confirm_name.strip() != t.name.strip():
        raise HTTPException(400, "Wpisz dokładną nazwę firmy, aby potwierdzić")
    if not verify_password(body.password, user.password_hash):
        raise HTTPException(400, "Błędne hasło")
    t.status, t.deletion_requested_at, t.deletion_requested_by = "deletion_pending", _now(), user.id
    members = list(db.scalars(select(TenantMember.user_id).where(TenantMember.tenant_id == t.id)))
    audit(db, user, "tenant_deletion_requested", "tenant", None, grace_days=GRACE_DAYS)
    for uid in members:
        end_sessions(db, uid, tenant_id=t.id)
    db.commit()
    clear_session_cookies(response)
    return {"ok": True, "delete_after": (t.deletion_requested_at + timedelta(days=GRACE_DAYS)).isoformat()}


def _pending_owned(db: Session, user: User):
    return db.execute(select(Tenant).join(TenantMember, TenantMember.tenant_id == Tenant.id).where(
        TenantMember.user_id == user.id, TenantMember.role == "owner",
        Tenant.status == "deletion_pending")).scalars().all()


@tenant_router.get("/deletions")
def pending_deletions(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Firmy tego Właściciela czekające na usunięcie (widoczne także bez aktywnej firmy – można cofnąć)."""
    return [{"tenant_id": str(t.id), "name": t.name, "requested_at": t.deletion_requested_at,
             "delete_after": t.deletion_requested_at + timedelta(days=GRACE_DAYS)} for t in _pending_owned(db, user)]


class CancelIn(BaseModel):
    tenant_id: str = Field(max_length=40)


@tenant_router.post("/deletion/cancel")
def cancel_deletion(body: CancelIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    t = next((t for t in _pending_owned(db, user) if str(t.id) == body.tenant_id.strip().lower()), None)
    if t is None:
        raise HTTPException(404, "Nie znaleziono")
    t.status, t.deletion_requested_at, t.deletion_requested_by = "active", None, None
    from ..tenancy import use_tenant

    with use_tenant(db, t.id):
        audit(db, user, "tenant_deletion_cancelled", "tenant", None)
    db.commit()
    return {"ok": True}


class AccountDeleteIn(BaseModel):
    password: str = Field(max_length=200)


@account_router.post("/account/delete")
def delete_account(body: AccountDeleteIn, response: Response, user: User = Depends(current_user),
                   db: Session = Depends(get_db)):
    """Usunięcie własnego konta (E7-04d): członkostwa usunięte, dane osobowe konta zanonimizowane, autorstwo
    w historii zostaje jako „Usunięty użytkownik #N”. Właściciel firmy musi ją najpierw przekazać lub usunąć."""
    from ..purge import anonymize_user_row

    if not verify_password(body.password, user.password_hash):
        raise HTTPException(400, "Błędne hasło")
    owned = db.scalar(select(TenantMember.id).join(Tenant).where(
        TenantMember.user_id == user.id, TenantMember.role == "owner", Tenant.status != "deleted").limit(1))
    if owned is not None:
        raise HTTPException(409, "Jesteś właścicielem firmy – najpierw przekaż ją innej osobie albo złóż wniosek o "
                                 "usunięcie firmy")
    for m in db.scalars(select(TenantMember).where(TenantMember.user_id == user.id)):
        db.delete(m)
    audit(db, user, "account_deleted", "user", user.id)
    db.flush()
    anonymize_user_row(db.connection(), user.id)
    db.commit()
    clear_session_cookies(response)
    return {"ok": True}
