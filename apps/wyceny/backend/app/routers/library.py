"""Normy robocizny (baza usług) i biblioteka zestawów montażowych."""

from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from .. import limits as L
from ..auth import audit, costs, current_user, editor
from .. import markets as M
from ..db import get_db
from ..models import (
    CompanySettings,
    Assembly,
    AssemblyEquipment,
    AssemblyLabor,
    AssemblyMaterial,
    AssemblyVersion,
    AssemblyLabor as _AL,
    DifficultyFactor,
    EstimateItem,
    LaborNorm,
    Material,
    Project,
    ProjectSection,
    User,
)
from ..services.catalog import item_from_assembly
from ..services.estimate import calculate_project
from .. import validators as V
from ..util import escape_like, get_or_404, jsonable, to_dict
from .settings import SURCHARGE_PRESETS

router = APIRouter(prefix="/api", tags=["biblioteki"])


# ---------- normy robocizny ----------


class LaborNormIn(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1)
    category: str = ""
    unit: str = "szt"
    norm_hours: Decimal = Field(ge=0, le=L.HOURS_MAX)
    hours_difficult: Decimal | None = Field(default=None, ge=0, le=L.HOURS_MAX)
    hours_very_difficult: Decimal | None = Field(default=None, ge=0, le=L.HOURS_MAX)
    trade_name: str = "Elektryk"
    conditions_note: str = ""
    reference: str = ""

    _code = field_validator("code", "name")(V.name)

    @model_validator(mode="after")
    def _monotonic(self):
        # trudniejsze warunki nie mogą oznaczać krótszej pracy
        if self.hours_difficult is not None and self.hours_difficult < self.norm_hours:
            raise ValueError("Norma „trudna” nie może być mniejsza niż norma podstawowa")
        if self.hours_very_difficult is not None and self.hours_very_difficult < max(
                self.norm_hours, self.hours_difficult or 0):
            raise ValueError("Norma „bardzo trudna” nie może być mniejsza niż „trudna” i podstawowa")
        return self


@router.get("/labor-norms")
def list_norms(q: str = "", archived: bool = False, _: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(LaborNorm).where(LaborNorm.archived.is_(archived))
    if q:
        like = f"%{escape_like(q)}%"
        stmt = stmt.where(or_(LaborNorm.name.ilike(like, escape="\\"), LaborNorm.code.ilike(like, escape="\\")))
    return [to_dict(n) for n in db.scalars(stmt.order_by(LaborNorm.category, LaborNorm.name))]


@router.post("/labor-norms")
def create_norm(body: LaborNormIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    if db.scalar(select(LaborNorm).where(LaborNorm.code == body.code)):
        raise HTTPException(409, f"Czynność o kodzie {body.code} już istnieje")
    n = LaborNorm(**body.model_dump())
    db.add(n)
    db.flush()
    audit(db, user, "create", "labor_norm", n.id, code=n.code)
    db.commit()
    return to_dict(n)


@router.put("/labor-norms/{nid}")
def update_norm(nid: int, body: LaborNormIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    n = get_or_404(db, LaborNorm, nid)
    old = str(n.norm_hours)
    for k, v in body.model_dump().items():
        setattr(n, k, v)
    n.is_demo = False
    audit(db, user, "update", "labor_norm", n.id, old_hours=old, new_hours=str(body.norm_hours))
    db.commit()
    return to_dict(n)


@router.post("/labor-norms/{nid}/archive")
def archive_norm(nid: int, archived: bool = True, user: User = Depends(editor), db: Session = Depends(get_db)):
    n = get_or_404(db, LaborNorm, nid)
    n.archived = archived
    audit(db, user, "archive" if archived else "unarchive", "labor_norm", nid)
    db.commit()
    return {"ok": True}


# ---------- zestawy ----------


class AsmMaterialIn(BaseModel):
    material_id: int
    quantity: Decimal = Field(ge=0, le=L.QTY_MAX)
    waste_pct: Decimal = Field(default=Decimal("0"), ge=0, le=500)


class AsmLaborIn(BaseModel):
    labor_norm_id: int
    quantity: Decimal = Field(default=Decimal("1"), ge=0, le=L.QTY_MAX)


class AsmEquipmentIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    unit: str = "mg"
    quantity: Decimal = Field(ge=0, le=L.QTY_MAX)
    unit_cost: Decimal = Field(default=Decimal("0"), ge=0, le=L.PRICE_MAX)
    currency: str = Field(default="PLN", pattern="^[A-Z]{3}$")


class AssemblyIn(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1)
    category: str = ""
    unit: str = "szt"
    description: str = ""
    tools: str = ""
    materials: list[AsmMaterialIn] = []
    labor: list[AsmLaborIn] = []
    equipment: list[AsmEquipmentIn] = []

    _code = field_validator("code", "name")(V.name)

    @field_validator("equipment")
    @classmethod
    def _equipment_named(cls, v):
        for e in v:
            if not e.name.strip():
                raise ValueError("Sprzęt musi mieć nazwę")
        return v


def assembly_out(a: Assembly) -> dict:
    d = to_dict(a)
    d["materials"] = [
        {"id": x.id, "material_id": x.material_id, "code": x.material.code, "name": x.material.name,
         "unit": x.material.unit, "quantity": str(x.quantity), "waste_pct": str(x.waste_pct),
         "archived": x.material.archived}
        for x in a.materials
    ]
    d["labor"] = [
        {"id": x.id, "labor_norm_id": x.labor_norm_id, "code": x.labor_norm.code, "name": x.labor_norm.name,
         "unit": x.labor_norm.unit, "quantity": str(x.quantity), "norm_hours": str(x.labor_norm.norm_hours),
         "trade_name": x.labor_norm.trade_name}
        for x in a.labor
    ]
    d["equipment"] = [to_dict(x) for x in a.equipment]
    return d


def _load(db: Session, aid: int) -> Assembly:
    a = db.scalar(select(Assembly).where(Assembly.id == aid).options(
        selectinload(Assembly.materials).selectinload(AssemblyMaterial.material),
        selectinload(Assembly.labor).selectinload(_AL.labor_norm),
        selectinload(Assembly.equipment)))
    if a is None:
        raise HTTPException(404, "Nie znaleziono zestawu")
    return a


@router.get("/assemblies")
def list_assemblies(q: str = "", category: str = "", archived: bool = False, _: User = Depends(current_user),
                    db: Session = Depends(get_db)):
    stmt = select(Assembly).where(Assembly.archived.is_(archived)).options(
        selectinload(Assembly.materials).selectinload(AssemblyMaterial.material),
        selectinload(Assembly.labor).selectinload(_AL.labor_norm), selectinload(Assembly.equipment))
    if q:
        like = f"%{escape_like(q)}%"
        stmt = stmt.where(or_(Assembly.name.ilike(like, escape="\\"), Assembly.code.ilike(like, escape="\\")))
    if category:
        stmt = stmt.where(Assembly.category == category)
    return [assembly_out(a) for a in db.scalars(stmt.order_by(Assembly.category, Assembly.name))]


def _signature(a: Assembly) -> tuple:
    return (a.code, a.name, a.category, a.unit, a.description, a.tools,
            tuple((x.material_id, Decimal(x.quantity), Decimal(x.waste_pct)) for x in a.materials),
            tuple((x.labor_norm_id, Decimal(x.quantity)) for x in a.labor),
            tuple((x.name, x.unit, Decimal(x.quantity), Decimal(x.unit_cost), x.currency) for x in a.equipment))


def _body_signature(b: AssemblyIn) -> tuple:
    return (b.code, b.name, b.category, b.unit, b.description, b.tools,
            tuple((x.material_id, Decimal(x.quantity), Decimal(x.waste_pct)) for x in b.materials),
            tuple((x.labor_norm_id, Decimal(x.quantity)) for x in b.labor),
            tuple((x.name, x.unit, Decimal(x.quantity), Decimal(x.unit_cost), x.currency) for x in b.equipment))


def _fill(db: Session, a: Assembly, body: AssemblyIn) -> None:
    a.code, a.name, a.category, a.unit = body.code, body.name, body.category, body.unit
    a.description, a.tools = body.description, body.tools
    a.materials.clear()
    a.labor.clear()
    a.equipment.clear()
    db.flush()
    for i, m in enumerate(body.materials):
        get_or_404(db, Material, m.material_id, f"Nie znaleziono materiału {m.material_id}")
        a.materials.append(AssemblyMaterial(material_id=m.material_id, quantity=m.quantity, waste_pct=m.waste_pct,
                                            sort=i))
    for i, l in enumerate(body.labor):
        get_or_404(db, LaborNorm, l.labor_norm_id, f"Nie znaleziono czynności {l.labor_norm_id}")
        a.labor.append(AssemblyLabor(labor_norm_id=l.labor_norm_id, quantity=l.quantity, sort=i))
    for i, e in enumerate(body.equipment):
        a.equipment.append(AssemblyEquipment(sort=i, **e.model_dump()))


def _snapshot(db: Session, a: Assembly, user_id: int | None) -> None:
    """Utrwala bieżący skład zestawu jako jego aktualną wersję (jeśli jeszcze nie zapisana)."""
    exists = db.scalar(select(AssemblyVersion.id).where(AssemblyVersion.assembly_id == a.id,
                                                        AssemblyVersion.version == a.version))
    if exists is None:
        data = jsonable({k: v for k, v in assembly_out(a).items() if k not in ("created_at", "updated_at", "tenant_id")})
        db.add(AssemblyVersion(assembly_id=a.id, version=a.version, data=data, created_by=user_id))
        db.flush()


@router.get("/assemblies/{aid}/versions")
def assembly_versions(aid: int, _: User = Depends(costs), db: Session = Depends(get_db)):
    """Historia składu zestawu (E5-04). Wersje zastąpione przed 0.7.0 nie były zapisywane – lista zaczyna się
    od wersji bieżącej w chwili aktualizacji programu."""
    a = _load(db, aid)
    rows = db.execute(select(AssemblyVersion, User.name).outerjoin(User, User.id == AssemblyVersion.created_by)
                      .where(AssemblyVersion.assembly_id == aid).order_by(AssemblyVersion.version.desc())).all()
    out = [{"version": v.version, "created_at": v.created_at.isoformat(), "user": n, "current": v.version == a.version}
           for v, n in rows]
    if not any(x["current"] for x in out):
        out.insert(0, {"version": a.version, "created_at": None, "user": None, "current": True})
    return out


@router.get("/assemblies/{aid}/versions/{version}")
def assembly_version(aid: int, version: int, _: User = Depends(costs), db: Session = Depends(get_db)):
    a = _load(db, aid)
    v = db.scalar(select(AssemblyVersion).where(AssemblyVersion.assembly_id == aid, AssemblyVersion.version == version))
    if v is not None:
        return {"version": v.version, "created_at": v.created_at.isoformat(), "current": v.version == a.version,
                **{"data": v.data}}
    if version == a.version:
        return {"version": a.version, "created_at": None, "current": True, "data": assembly_out(a)}
    raise HTTPException(404, f"Wersja {version} zestawu nie została zapisana (zastąpiona przed wprowadzeniem "
                             "historii zestawów w 0.7.0)")


@router.get("/assemblies/{aid}")
def get_assembly(aid: int, _: User = Depends(current_user), db: Session = Depends(get_db)):
    return assembly_out(_load(db, aid))


@router.post("/assemblies")
def create_assembly(body: AssemblyIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    if db.scalar(select(Assembly).where(Assembly.code == body.code)):
        raise HTTPException(409, f"Zestaw o kodzie {body.code} już istnieje")
    a = Assembly(code=body.code, name=body.name)
    db.add(a)
    _fill(db, a, body)
    db.flush()
    _snapshot(db, _load(db, a.id), user.id)
    audit(db, user, "create", "assembly", a.id, code=a.code)
    db.commit()
    return assembly_out(_load(db, a.id))


@router.put("/assemblies/{aid}")
def update_assembly(aid: int, body: AssemblyIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    """Zmiana zestawu zwiększa jego wersję. Projekty mają własne kopie i NIE są zmieniane."""
    a = _load(db, aid)
    if a.archived:
        raise HTTPException(409, "Zestaw jest zarchiwizowany – przywróć go z archiwum, żeby go edytować")
    if db.scalar(select(Assembly).where(Assembly.code == body.code, Assembly.id != aid)):
        raise HTTPException(409, f"Kod {body.code} jest już używany")
    if _signature(a) == _body_signature(body):  # zapis bez zmian nie tworzy nowej wersji zestawu
        return assembly_out(a)
    _snapshot(db, a, None)  # wersja zastępowana – utrwalona przed zmianą (E5-04)
    _fill(db, a, body)
    a.version += 1
    a.is_demo = False
    db.flush()
    db.expire(a)
    _snapshot(db, _load(db, aid), user.id)
    audit(db, user, "update", "assembly", a.id, version=a.version)
    db.commit()
    return assembly_out(_load(db, aid))


@router.post("/assemblies/{aid}/duplicate")
def duplicate_assembly(aid: int, user: User = Depends(editor), db: Session = Depends(get_db)):
    a = _load(db, aid)
    n = 2
    while db.scalar(select(Assembly).where(Assembly.code == f"{a.code}-K{n}")):
        n += 1
    body = AssemblyIn(code=f"{a.code}-K{n}", name=f"{a.name} (kopia)", category=a.category, unit=a.unit,
                      description=a.description, tools=a.tools,
                      materials=[AsmMaterialIn(material_id=x.material_id, quantity=x.quantity,
                                               waste_pct=x.waste_pct) for x in a.materials],
                      labor=[AsmLaborIn(labor_norm_id=x.labor_norm_id, quantity=x.quantity) for x in a.labor],
                      equipment=[AsmEquipmentIn(name=x.name, unit=x.unit, quantity=x.quantity,
                                                unit_cost=x.unit_cost, currency=x.currency) for x in a.equipment])
    return create_assembly(body, user, db)


@router.post("/assemblies/{aid}/archive")
def archive_assembly(aid: int, archived: bool = True, user: User = Depends(editor), db: Session = Depends(get_db)):
    a = get_or_404(db, Assembly, aid)
    a.archived = archived
    audit(db, user, "archive" if archived else "unarchive", "assembly", aid)
    db.commit()
    return {"ok": True}


@router.get("/assemblies/{aid}/usage")
def assembly_usage(aid: int, _: User = Depends(current_user), db: Session = Depends(get_db)):
    get_or_404(db, Assembly, aid)  # zestaw innej firmy = 404, nie pusta lista
    rows = db.execute(
        select(Project.id, Project.number, Project.name, func.count(EstimateItem.id))
        .join(ProjectSection, ProjectSection.project_id == Project.id)
        .join(EstimateItem, EstimateItem.section_id == ProjectSection.id)
        .where(EstimateItem.source_type == "assembly", EstimateItem.source_id == aid,
               Project.deleted_at.is_(None))
        .group_by(Project.id, Project.number, Project.name)).all()
    return [{"project_id": r[0], "number": r[1], "name": r[2], "items": r[3]} for r in rows]


@router.get("/assemblies/{aid}/preview")
def preview_assembly(aid: int, country: str = "PL", currency: str = "PLN", quantity: Decimal = Decimal("1"),
                     _: User = Depends(current_user), db: Session = Depends(get_db)):
    """Koszt materiałów, robocizny i cena sprzedaży zestawu wg aktualnych cen i domyślnych narzutów.

    Liczone tym samym silnikiem co projekty (tymczasowy projekt w pamięci, nic nie jest zapisywane).
    """
    M.require_market(country)
    M.require_currency(currency)
    a = _load(db, aid)
    c = db.scalar(select(CompanySettings))  # GET bez zapisu (M-16)
    default_surcharges = c.default_surcharges if c else SURCHARGE_PRESETS["wykonawczy"]["surcharges"]
    factors = db.scalars(select(DifficultyFactor)).all()
    p = Project(number="PODGLĄD", name="podgląd", country=country, currency=currency, vat_rate=Decimal("0"),
                surcharges=default_surcharges or [], method="detailed", default_level="standard",
                level_factors={f.code: str(f.multiplier) for f in factors if f.kind == "level"},
                condition_factors={f.code: str(f.multiplier) for f in factors if f.kind == "condition"},
                conditions=[], crew_size=1, hours_per_day=Decimal("8"), productivity=Decimal("1"))
    item = item_from_assembly(db, a, p, quantity)
    item.id = 0
    p.sections = [ProjectSection(id=0, name="podgląd", items=[item])]
    _, rj = calculate_project(p)
    db.expunge_all()
    i = rj["sections"][0]["items"][0]
    return {"currency": currency, "quantity": str(quantity), "costs": i["costs"], "direct_cost": i["direct_cost"],
            "labor_hours": i["labor_hours"], "unit_price": i["unit_price"], "value": i["value"],
            "margin": i["margin"], "lines": i["lines"], "warnings": i["warnings"],
            "surcharges_used": rj["surcharges"]}
