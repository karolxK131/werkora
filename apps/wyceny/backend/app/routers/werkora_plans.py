"""Werkora (wspólna baza, faza 5): plany Projektowania zapisywane na serwerze firmy.

Projektowanie działa w przeglądarce i dalej pracuje bez sieci; ten zestaw tras przechowuje pliki .planer
firmy, żeby plan był dostępny z każdego urządzenia. Zapis podaje rewizję, od której zaczęto zmiany
(``base_revision``) – jeśli ktoś w międzyczasie zapisał nowszą, odpowiedź 409 z bieżącą rewizją
(program pyta, czy nadpisać, czy pobrać wersję z serwera). Trasy leżą pod /api/platform/, bo dotyczą
modułu Projektowanie, nie Wycen; dostęp ma każdy z rolą w module PROJECTS.
"""

from __future__ import annotations

import io
import json
import uuid
import zipfile

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth import audit, current_user
from ..config import settings
from ..db import get_db
from ..models import PlanFile, Project, User
from ..platform import active_modules, user_module_roles
from ..storage import get_storage, sha256_bytes

router = APIRouter(prefix="/api/platform/plans", tags=["werkora"])

NO_PROJECTS = "Nie masz dostępu do modułu Projektowanie"
NO_PROJECTS_EDIT = "Rola „podgląd” w Projektowaniu nie pozwala zapisywać planów"
WRITE_ROLES = ("owner", "admin", "designer")
ZIP_MAGIC = b"PK\x03\x04"
PLANER_FORMAT = "planer-instalacji"
MAX_PLANS_PER_TENANT = 1000
MAX_UNPACKED_MB = 400  # ochrona przed „bombą” ZIP: suma rozmiarów po rozpakowaniu


def validate_planer(data: bytes) -> None:
    """Sprawdza, że to plik .planer (ZIP z manifest.json i project.json), a nie dowolne archiwum."""
    bad = HTTPException(422, "To nie jest plik projektu Projektowania")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = z.infolist()
            if sum(i.file_size for i in infos) > MAX_UNPACKED_MB * 1024 * 1024:
                raise HTTPException(422, "Plan jest za duży po rozpakowaniu")
            names = {i.filename for i in infos}
            if "manifest.json" not in names or "project.json" not in names:
                raise bad
            manifest = json.loads(z.read("manifest.json"))
            project = json.loads(z.read("project.json"))
    except HTTPException:
        raise
    except (zipfile.BadZipFile, ValueError, KeyError, RuntimeError, OSError):
        raise bad from None
    if not isinstance(manifest, dict) or manifest.get("format") != PLANER_FORMAT or not isinstance(project, dict):
        raise bad


def projects_user(user: User = Depends(current_user), db: Session = Depends(get_db)) -> User:
    role = user_module_roles(db, user, user.tenant_role, active_modules(db)).get("PROJECTS")
    if role is None:
        raise HTTPException(403, NO_PROJECTS)
    user.projects_role = role  # atrybut pomocniczy (nie kolumna)
    return user


def projects_editor(user: User = Depends(projects_user)) -> User:
    if user.projects_role not in WRITE_ROLES:
        raise HTTPException(403, NO_PROJECTS_EDIT)
    return user


def _meta(f: PlanFile) -> dict:
    return {"uid": str(f.uid), "name": f.name, "revision": f.revision, "size": f.size, "sha256": f.sha256,
            "updated_at": f.updated_at, "updated_by": f.updated_by.name if f.updated_by else None,
            "estimate_project_id": f.estimate_project_id}


def _get(db: Session, uid: uuid.UUID, lock: bool = False) -> PlanFile | None:
    stmt = select(PlanFile).where(PlanFile.uid == uid)
    return db.scalar(stmt.with_for_update() if lock else stmt)


def _conflict(f: PlanFile) -> JSONResponse:
    return JSONResponse(status_code=409, content={
        "detail": f"Plan został w międzyczasie zapisany na serwerze ({f.updated_by.name if f.updated_by else 'inne urządzenie'})",
        "revision": f.revision, "updated_at": f.updated_at.isoformat() if f.updated_at else None})


@router.get("")
def list_plans(_: User = Depends(projects_user), db: Session = Depends(get_db)):
    return [_meta(f) for f in db.scalars(select(PlanFile).order_by(PlanFile.updated_at.desc()))]


@router.get("/{uid}")
def get_plan(uid: uuid.UUID, _: User = Depends(projects_user), db: Session = Depends(get_db)):
    f = _get(db, uid)
    if f is None:
        raise HTTPException(404, "Nie znaleziono planu")
    data = get_storage().get(f.storage_key)
    return Response(content=data, media_type="application/x-planer",
                    headers={"X-Plan-Revision": str(f.revision), "Cache-Control": "no-store"})


@router.put("/{uid}")
async def save_plan(uid: uuid.UUID, request: Request, name: str = Query(min_length=1, max_length=200),
                    base_revision: int = Query(ge=0), estimate_project_id: int | None = Query(default=None, ge=1),
                    user: User = Depends(projects_editor), db: Session = Depends(get_db)):
    data = await request.body()
    if not data.startswith(ZIP_MAGIC):
        raise HTTPException(422, "To nie jest plik projektu Projektowania")
    if len(data) > settings.max_request_mb * 1024 * 1024:
        raise HTTPException(413, "Plan jest za duży")
    validate_planer(data)
    if estimate_project_id is not None and db.get(Project, estimate_project_id) is None:
        raise HTTPException(422, "Nie znaleziono zlecenia w Wycenach")
    f = _get(db, uid, lock=True)
    if f is not None and f.revision != base_revision:
        return _conflict(f)
    if f is None and base_revision != 0:
        raise HTTPException(404, "Planu nie ma już na serwerze – zapisz go jako nowy")
    if f is None and (db.scalar(select(func.count()).select_from(PlanFile)) or 0) >= MAX_PLANS_PER_TENANT:
        raise HTTPException(422, f"Osiągnięto limit {MAX_PLANS_PER_TENANT} planów w firmie – usuń niepotrzebne")
    old_key = f.storage_key if f else None
    revision = (f.revision + 1) if f else 1
    key = f"{user.tenant_id}/plans/{uid}/{revision}.planer"
    st = get_storage()
    st.put(key, data)
    if f is None:
        f = PlanFile(uid=uid, name=name, revision=revision, size=len(data), sha256=sha256_bytes(data),
                     storage_key=key, updated_by_id=user.id, estimate_project_id=estimate_project_id)
        db.add(f)
    else:
        f.name, f.revision, f.size, f.sha256, f.storage_key = name, revision, len(data), sha256_bytes(data), key
        f.updated_by_id = user.id
        if estimate_project_id is not None:
            f.estimate_project_id = estimate_project_id
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        st.delete(key)
        raise HTTPException(409, "Plan zapisano jednocześnie z innego urządzenia – spróbuj ponownie") from None
    audit(db, user, "plan_save", "plan_file", f.id, uid=str(uid), revision=revision, size=len(data))
    db.commit()
    if old_key and old_key != key:
        try:
            st.delete(old_key)
        except Exception:  # noqa: BLE001 – stara rewizja zostaje jako sierota; nie psuje zapisu
            pass
    db.refresh(f)
    return _meta(f)


@router.delete("/{uid}")
def delete_plan(uid: uuid.UUID, user: User = Depends(projects_editor), db: Session = Depends(get_db)):
    f = _get(db, uid, lock=True)
    if f is None:
        raise HTTPException(404, "Nie znaleziono planu")
    key = f.storage_key
    audit(db, user, "plan_delete", "plan_file", f.id, uid=str(uid), name=f.name)
    db.delete(f)
    db.commit()
    try:
        get_storage().delete(key)
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True}
