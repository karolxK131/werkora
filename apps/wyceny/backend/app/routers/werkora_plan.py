"""Werkora (wspólna baza, faza 4b): materiały z Projektowania jako pozycje wyceny.

Projektowanie (Planer) działa w przeglądarce; na prośbę użytkownika wysyła zestawienie materiałów planu
do wybranego zlecenia. Powstaje nowa sekcja „Projektowanie: <plan>”, a w niej pozycje: materiał z biblioteki
firmy o tej samej nazwie (z ceną i dostawcą jak przy ręcznym dodaniu) albo pozycja ręczna bez ceny do
uzupełnienia. Ponowne wysłanie dodaje kolejną sekcję – nic nie jest nadpisywane. Nazwa z planu jest dopasowywana
do biblioteki dokładnie albo (gdy jednoznacznie) po początku nazwy.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import limits as L
from ..auth import editor
from ..db import get_db
from ..models import EstimateItem, Material, ProjectSection, User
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
    sec = ProjectSection(name=f"Projektowanie: {body.plan_name}"[:200], sort=len(p.sections))
    p.sections.append(sec)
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
    touch(db, p, user, "plan_import", plan=body.plan_name, matched=matched, manual=manual, skipped=skipped)
    full = commit_full(db, p)
    return {"project_id": p.id, "section_id": sec.id, "matched": matched, "manual": manual, "skipped": skipped,
            "project": full}
