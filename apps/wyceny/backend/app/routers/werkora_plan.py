"""Werkora (wspólna baza, faza 4b): materiały z Projektowania jako pozycje wyceny.

Projektowanie (Planer) działa w przeglądarce; na prośbę użytkownika wysyła zestawienie materiałów planu
do wybranego zlecenia. Powstaje nowa sekcja „Projektowanie: <plan>”, a w niej pozycje: materiał z biblioteki
firmy o tej samej nazwie (z ceną i dostawcą jak przy ręcznym dodaniu) albo pozycja ręczna bez ceny do
uzupełnienia. Nazwa z planu jest dopasowywana do biblioteki dokładnie albo (gdy jednoznacznie) po początku nazwy.

D-W8: gdy Projektowanie poda ``plan_uid``, sekcja zapamiętuje plan (``source_plan_uid``). Ponowne wysłanie tego
samego planu do tego samego zlecenia ZASTĘPUJE pozycje tej sekcji (nazwa sekcji się aktualizuje), a inne,
ręcznie dodane sekcje zostają. Zlecenie zablokowane (wysłana oferta) odrzuca zapis jak każda zmiana.
Plan zapisany na serwerze dostaje ``estimate_project_id`` (powiązanie plan ↔ zlecenie).
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import limits as L
from ..auth import editor
from ..db import get_db
from ..immutability import LOCKED_STATUSES
from ..models import EstimateItem, Material, PlanFile, Project, ProjectSection, User
from ..services.catalog import item_from_material
from .projects import commit_full, load_project, touch

router = APIRouter(prefix="/api", tags=["werkora"])

UNITS = {"szt.": "szt", "szt": "szt", "m": "m", "mb": "m", "kpl": "kpl", "kpl.": "kpl"}


class PlanLine(BaseModel):
    group: str = Field(default="", max_length=40)
    name: str = Field(min_length=1, max_length=300)
    unit: str = Field(default="szt", max_length=20)
    quantity: Decimal | None = Field(default=None, ge=0, le=L.QTY_MAX)
    note: str = Field(default="", max_length=300)


class PlanImport(BaseModel):
    plan_name: str = Field(min_length=1, max_length=200)
    source: Literal["planer"] = "planer"
    plan_uid: uuid.UUID | None = None  # identyfikator planu (uid projektu .planer) – włącza „zastąp sekcję z tego planu”
    lines: list[PlanLine] = Field(min_length=1, max_length=500)


def find_material(db: Session, name: str) -> Material | None:
    """Materiał z biblioteki dla nazwy z planu: dokładna nazwa, kod/nr katalogowy, a w ostateczności jedyny
    materiał, którego nazwa zaczyna się od nazwy z planu (np. „Gniazdo … z uziemieniem” → „… Karo biały”).
    Niejednoznaczne dopasowanie (kilka wariantów) zostaje pozycją ręczną – lepiej bez ceny niż z cudzą."""
    n = name.strip().lower()
    live = Material.archived.is_(False)
    for cond in (func.lower(Material.name) == n, func.lower(Material.code) == n, func.lower(Material.catalog_no) == n):
        m = db.scalar(select(Material).where(cond, live).order_by(Material.id).limit(1))
        if m is not None:
            return m
    if len(n) < 6:
        return None
    esc = n.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    found = db.scalars(select(Material).where(func.lower(Material.name).like(f"{esc}%", escape="\\"), live)
                       .order_by(Material.id).limit(2)).all()
    return found[0] if len(found) == 1 else None


@router.post("/projects/{pid}/plan-import")
def import_plan(pid: int, body: PlanImport, user: User = Depends(editor), db: Session = Depends(get_db)):
    p = load_project(db, pid)
    name = f"Projektowanie: {body.plan_name}"[:200]
    sec = _linked_section(p, body.plan_uid)
    replaced = sec is not None
    replaced_items = len(sec.items) if sec is not None else 0
    if sec is None:
        sec = ProjectSection(name=name, sort=len(p.sections), source_plan_uid=body.plan_uid)
        p.sections.append(sec)
    else:
        sec.name = name  # nazwa planu mogła się zmienić
        sec.items.clear()  # stare pozycje znikają (ręczne zmiany w tej sekcji są tracone – ostrzega Projektowanie)
        db.flush()
    matched = manual = skipped = 0
    for line in body.lines:
        if line.quantity is None or line.quantity == 0:
            skipped += 1  # brak skali na planie albo zero – do uzupełnienia ręcznie w Projektowaniu
            continue
        mat = find_material(db, line.name)
        if mat is not None:
            item = item_from_material(db, mat, p, line.quantity)
            matched += 1
        else:
            item = EstimateItem(name=line.name.strip(), unit=UNITS.get(line.unit.strip().lower(), line.unit.strip()),
                                quantity=line.quantity, source_type="manual")
            manual += 1
        item.notes = " – ".join(x for x in ("Z Projektowania", line.group.strip(), line.note.strip()) if x)
        item.sort = len(sec.items)
        sec.items.append(item)
    touch(db, p, user, "plan_import", plan=body.plan_name, matched=matched, manual=manual, skipped=skipped,
          replaced=replaced, plan_uid=str(body.plan_uid) if body.plan_uid else None)
    if body.plan_uid is not None:  # plan zapisany na serwerze firmy wie, do którego zlecenia trafił (R2 4)
        plan = db.scalar(select(PlanFile).where(PlanFile.uid == body.plan_uid))
        if plan is not None:
            plan.estimate_project_id = p.id
    full = commit_full(db, p)
    return {"project_id": p.id, "section_id": sec.id, "section_name": name, "matched": matched, "manual": manual,
            "skipped": skipped, "replaced": replaced, "replaced_items": replaced_items, "project": full}


def _linked_section(p, plan_uid: uuid.UUID | None) -> ProjectSection | None:
    if plan_uid is None:
        return None
    return next((s for s in p.sections if s.source_plan_uid == plan_uid), None)


@router.get("/plan-links")
def plan_links(plan_uid: uuid.UUID | None = None, _: User = Depends(editor), db: Session = Depends(get_db)):
    """Zlecenia (niewyrzucone do kosza), w których jest sekcja z tego planu – Projektowanie ostrzega przed
    zastąpieniem. Tylko nazwy i liczby, bez kwot."""
    if plan_uid is None:
        return []
    rows = db.execute(select(ProjectSection, Project).join(Project, Project.id == ProjectSection.project_id)
                      .where(ProjectSection.source_plan_uid == plan_uid, Project.deleted_at.is_(None))
                      .order_by(Project.id)).all()
    return [{"project_id": p.id, "project_number": p.number, "project_name": p.name, "status": p.status,
             "locked": p.status in LOCKED_STATUSES, "section_id": s.id, "section_name": s.name,
             "items": len(s.items)} for s, p in rows]
