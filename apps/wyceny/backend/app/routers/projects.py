"""Projekty (wyceny): sekcje, pozycje, składniki, wersje, warianty, kalkulatory."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.orm.attributes import set_committed_value

from .. import engine as E
from .. import limits as L
from .. import validators as V_
from ..auth import audit, current_user, editor
from ..permissions import allowed
from .. import markets as M
from ..db import get_db
from ..immutability import LOCKED_MSG, LOCKED_STATUSES, LockedError, allow_reopen
from ..models import (
    PROJECT_STATUSES,
    Assembly,
    AssemblyLabor,
    AssemblyMaterial,
    AuditLog,
    Client,
    CompanySettings,
    DifficultyFactor,
    EstimateItem,
    ItemComponent,
    LaborNorm,
    Market,
    Offer,
    Material,
    Project,
    ProjectSection,
    ProjectTemplate,
    ProjectVersion,
    Supplier,
    User,
)
from ..services import versions as V
from ..services.catalog import (
    item_from_assembly,
    item_from_labor,
    item_from_material,
    labor_component,
    material_component,
    refresh_prices,
)
from ..services.estimate import calculate_project, project_to_dict, recalc_and_cache
from ..util import check_ref, escape_like, eval_quantity, get_or_404, to_dict
from .settings import SurchargeIn, company, validate_surcharges

STATUS_PL = {"new": "Nowy", "in_progress": "W trakcie wyceny", "ready": "Gotowy do wysłania", "sent": "Wysłany",
             "awaiting": "Oczekuje na odpowiedź", "accepted": "Zaakceptowany", "rejected": "Odrzucony",
             "in_execution": "W realizacji", "completed": "Zakończony", "archived": "Zarchiwizowany"}
REV_CONFLICT_MSG = ("Ten projekt został w międzyczasie zmieniony (w innej karcie przeglądarki lub przez inną osobę). "
                    "Pokazujemy już aktualny stan – sprawdź go i ponów zmianę.")


def _capture_client_state(request: Request, db: Session = Depends(get_db)) -> None:
    """Nagłówki klienta: X-Project-Rev („id:rev” projektu, który użytkownik widzi) do wersjonowania optymistycznego
    oraz X-Partial (odpowiedź tylko z zmienioną sekcją – przy dużych kosztorysach)."""
    h = request.headers.get("x-project-rev", "")
    pid, _, rev = h.partition(":")
    if pid.isdigit() and rev.isdigit():
        db.info["client_rev"] = (int(pid), int(rev))
    db.info["partial"] = request.headers.get("x-partial") == "1"


router = APIRouter(prefix="/api", tags=["projekty"], dependencies=[Depends(_capture_client_state)])


def rev_conflict(msg: str = REV_CONFLICT_MSG) -> HTTPException:
    """409 rozpoznawany przez interfejs (nagłówek X-Conflict) – odświeża projekt i pokazuje komunikat."""
    return HTTPException(409, msg, headers={"X-Conflict": "rev"})


def bump_rev(db: Session, p: Project) -> None:
    """Zwiększa licznik zmian projektu atomowo. Gdy klient podał stan, który widział, a projekt jest już nowszy
    – 409 (nikt nie nadpisuje po cichu cudzych zmian)."""
    seen = db.info.get("client_rev")
    expected = seen[1] if seen and seen[0] == p.id else None
    cond = [Project.id == p.id]
    if expected is not None:
        cond.append(Project.rev == expected)
    new = db.execute(update(Project).where(*cond).values(rev=Project.rev + 1).returning(Project.rev)).scalar()
    if new is None:
        raise rev_conflict()
    set_committed_value(p, "rev", new)

DEFAULT_SECTIONS = [
    "Instalacja oświetleniowa",
    "Instalacja gniazd 230 V",
    "Instalacja siłowa 400 V",
    "Instalacja rozdzielcza",
    "Trasy kablowe",
    "Instalacja LAN",
    "Instalacja alarmowa",
    "Monitoring",
    "Uziemienie",
    "Pomiary elektryczne",
    "Uruchomienie instalacji",
    "Prace dodatkowe",
]


def load_project(db: Session, pid: int, include_deleted: bool = False) -> Project:
    p = db.scalar(
        select(Project)
        .where(Project.id == pid)
        .options(
            selectinload(Project.sections).selectinload(ProjectSection.items).selectinload(EstimateItem.components),
            selectinload(Project.client),
        )
    )
    if p is None or (p.deleted_at and not include_deleted):
        raise HTTPException(404, "Nie znaleziono projektu")
    return p


PROJECT_LIST_FIELDS = ["id", "number", "name", "client_id", "object_type", "status", "country", "currency",
                       "total_net", "total_gross", "total_margin", "total_hours", "created_at", "updated_at",
                       "deadline", "variant_group", "variant_name", "is_demo", "deleted_at"]


def project_brief(p: Project) -> dict:
    d = {k: v for k, v in to_dict(p).items() if k in PROJECT_LIST_FIELDS}
    d["client_name"] = p.client.name if p.client else ""
    return d


def project_full(db: Session, p: Project, persist: bool = True, only_sections: set[int] | None = None) -> dict:
    """Pełny projekt z kalkulacją. persist=False: tylko odczyt (GET), bez zmiany sum podręcznych (M-16).
    only_sections: odpowiedź częściowa – tylko wskazane sekcje (i ich wyniki), reszta bez zmian po stronie klienta."""
    rj = recalc_and_cache(p) if persist else calculate_project(p)[1]
    d = to_dict(p)
    d["client"] = to_dict(p.client) if p.client else None
    if only_sections is not None:
        rj = {**rj, "sections": [s for s in rj["sections"] if int(s["id"]) in only_sections]}
        d["partial"] = True
    d["sections"] = [
        {
            **to_dict(s),
            "items": [
                {**to_dict(it), "components": [to_dict(c) for c in it.components]}
                for it in s.items
            ],
        }
        for s in p.sections if only_sections is None or s.id in only_sections
    ]
    d["calculation"] = rj
    d["locked"] = p.status in LOCKED_STATUSES
    d["versions"] = [
        {"id": v.id, "number": v.number, "label": v.label, "created_at": v.created_at.isoformat(),
         "net": v.totals.get("net"), "gross": v.totals.get("gross"), "status": v.status,
         "approved_at": v.approved_at.isoformat() if v.approved_at else None}
        for v in db.scalars(select(ProjectVersion).where(ProjectVersion.project_id == p.id)
                            .order_by(ProjectVersion.number.desc()))
    ]
    return d


def touch(db: Session, p: Project, user: User, action: str, entity: str = "project", entity_id=None, **detail):
    bump_rev(db, p)
    p.updated_at = datetime.now(timezone.utc)
    if p.status == "new" and action in ("add_item", "update_item", "add_section"):
        p.status = "in_progress"
    audit(db, user, action, entity, entity_id if entity_id is not None else p.id, project_id=p.id, **detail)


def commit_full(db: Session, p: Project, sections: set[int | None] | None = None) -> dict:
    """Zapis i pełny stan projektu. sections: gdy klient prosi o odpowiedź częściową (X-Partial), a zmiana dotyczy
    tylko wskazanych sekcji – odsyłamy tylko je (plus sumy projektu); nowe/usunięte sekcje zawsze pełną odpowiedzią."""
    db.flush()
    db.expire(p, ["sections"])
    p = load_project(db, p.id, include_deleted=True)
    only = None
    if sections and db.info.get("partial") and None not in sections:
        only = {int(x) for x in sections}
    out = project_full(db, p, only_sections=only)
    db.commit()
    return out


# ---------- lista / tworzenie ----------


@router.get("/projects")
def list_projects(q: str = "", status: str = "", deleted: bool = False, user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    stmt = select(Project).options(selectinload(Project.client))
    stmt = stmt.where(Project.deleted_at.is_not(None) if deleted else Project.deleted_at.is_(None))
    if q:
        like = f"%{escape_like(q)}%"  # „%” i „_” w wyszukiwarce są zwykłymi znakami
        stmt = stmt.outerjoin(Client).where(or_(Project.name.ilike(like, escape="\\"),
                                                Project.number.ilike(like, escape="\\"),
                                                Client.name.ilike(like, escape="\\")))
    if status:
        stmt = stmt.where(Project.status.in_(status.split(",")))
    rows = [project_brief(p) for p in db.scalars(stmt.order_by(Project.updated_at.desc()))]
    if not allowed(getattr(user, "tenant_role", None), "costs"):
        # Karol 17.12: pracownik widzi na liście tylko kwoty brutto – bez netto i marży
        for r in rows:
            r.pop("total_net", None)
            r.pop("total_margin", None)
    return rows


def _clean_name(v: str | None) -> str | None:
    """Nazwa nie może być pusta ani składać się z samych spacji (B14/B16)."""
    if v is None:
        return None
    v = v.strip()
    if not v:
        raise ValueError("Nazwa nie może być pusta")
    return v


class ClientInline(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    contact_person: str = Field(default="", max_length=200)
    email: str = ""
    phone: str = ""
    address: str = ""
    tax_id: str = ""

    _name = field_validator("name")(V_.name)
    _email = field_validator("email")(V_.email)
    _phone = field_validator("phone")(V_.phone)
    _tax = field_validator("tax_id")(V_.tax_id)


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1)
    client_id: int | None = None
    new_client: ClientInline | None = None
    country: str = Field(default="PL", pattern="^[A-Z]{2}$")
    object_type: str = ""
    installation_type: str = ""
    investment_address: str = ""
    area_m2: Decimal | None = Field(default=None, ge=0, le=L.AREA_MAX)
    floors: int | None = Field(default=None, ge=0, le=500)
    deadline: date | None = Field(default=None, ge=date(2000, 1, 1), le=date(2100, 12, 31))
    notes: str = ""
    start: Literal["empty", "sections", "template", "project"] = "sections"
    template_id: int | None = None
    source_project_id: int | None = None
    template_scale: Decimal | None = Field(default=None, gt=0, le=L.SCALE_MAX)  # przeskalowanie ilości szablonu (np. powierzchnia/powierzchnia szablonu)

    _name = field_validator("name")(_clean_name)


def next_number(db: Session, prefix: str) -> str:
    year = date.today().year
    # Szeregowanie numeracji projektów (PostgreSQL): blokada jedynego wiersza ustawień firmy do końca
    # transakcji. W etapie 3 – wiersz ustawień danej firmy.
    db.execute(select(CompanySettings.id).order_by(CompanySettings.id).limit(1).with_for_update())
    pat = f"{escape_like(prefix)}/{year}/%"  # prefiks z „%”/„_” nie działa jak wieloznacznik
    nums = db.scalars(select(Project.number).where(Project.number.like(pat, escape="\\"))).all()
    n = max([int(x.rsplit("/", 1)[1]) for x in nums if x.rsplit("/", 1)[1].isdigit()] or [0]) + 1
    return f"{prefix}/{year}/{n:03d}"


def factors(db: Session) -> tuple[dict, dict]:
    fs = db.scalars(select(DifficultyFactor)).all()
    return ({f.code: str(f.multiplier) for f in fs if f.kind == "level"},
            {f.code: str(f.multiplier) for f in fs if f.kind == "condition"})


ONE_OFF_UNITS = {"kpl", "komplet", "zestaw", "usł", "usł.", "ryczałt"}  # jednostki elementów jednorazowych


def apply_template(db: Session, p: Project, t: ProjectTemplate, scale: Decimal | None) -> list[str]:
    missing = []
    for si, s in enumerate(t.data.get("sections", [])):
        sec = ProjectSection(name=s["name"], sort=si)
        p.sections.append(sec)
        for ii, it in enumerate(s.get("items", [])):
            a = db.scalar(select(Assembly).where(Assembly.code == it["assembly"]).options(
                selectinload(Assembly.materials).selectinload(AssemblyMaterial.material),
                selectinload(Assembly.labor).selectinload(AssemblyLabor.labor_norm),
                selectinload(Assembly.equipment)))
            if a is None:
                missing.append(it["assembly"])
                continue
            qty = Decimal(str(it["quantity"]))
            # skalujemy tylko ilości zależne od wielkości obiektu; elementy jednorazowe (komplet: rozdzielnica,
            # protokół pomiarów, uruchomienie) zostają bez zmian. Zaokrąglenie „w górę od .5”, min. 1.
            one_off = it.get("scale") is False or (a.unit or "").strip().lower().rstrip(".") in ONE_OFF_UNITS
            if scale and not one_off:
                qty = max((qty * scale).quantize(Decimal("1"), rounding=ROUND_HALF_UP), Decimal("1"))
            item = item_from_assembly(db, a, p, qty)
            item.sort = ii
            sec.items.append(item)
    return missing


def _require_subset(ids, allowed: set, msg: str) -> None:
    """Identyfikatory spoza projektu (np. innej firmy) = 404 zamiast cichego pominięcia (etap 3b, E3-06)."""
    extra = set(ids) - allowed
    if extra:
        raise HTTPException(404, f"{msg}: {', '.join(map(str, sorted(extra)))}")


def _require_member(db: Session, user_id: int) -> None:
    """Osoba odpowiedzialna musi być aktywnym członkiem aktywnej firmy."""
    from ..models import TenantMember
    from ..tenancy import current_tenant

    ok = db.scalar(select(TenantMember.id).where(TenantMember.tenant_id == current_tenant(db),
                                                 TenantMember.user_id == user_id, TenantMember.active.is_(True)))
    if ok is None:
        raise HTTPException(404, "Nie znaleziono użytkownika w tej firmie")


@router.post("/projects")
def create_project(body: ProjectCreate, user: User = Depends(editor), db: Session = Depends(get_db)):
    c = company(db)
    market = db.get(Market, body.country)
    if market is None:
        raise HTTPException(422, f"Nieobsługiwany kraj {body.country}")
    M.require_market(market.code)
    client_id = body.client_id
    check_ref(db, Client, client_id, "Nie znaleziono klienta")
    if body.new_client:
        cl = Client(**body.new_client.model_dump())
        db.add(cl)
        db.flush()
        audit(db, user, "create", "client", cl.id, name=cl.name)
        client_id = cl.id
    lf, cf = factors(db)
    p = Project(
        number=next_number(db, c.project_number_prefix or "W"),
        name=body.name,
        client_id=client_id,
        country=market.code,
        currency=market.currency,
        vat_rate=market.default_vat,
        offer_language=market.language,
        object_type=body.object_type,
        installation_type=body.installation_type,
        investment_address=body.investment_address,
        area_m2=body.area_m2,
        floors=body.floors,
        deadline=body.deadline,
        notes=body.notes,
        responsible_id=user.id,
        surcharges=c.default_surcharges or [],
        level_factors=lf,
        condition_factors=cf,
        crew_size=c.crew_size,
        hours_per_day=c.hours_per_day,
    )
    db.add(p)
    db.flush()
    warnings: list[str] = []
    if body.start == "sections":
        for i, n in enumerate(DEFAULT_SECTIONS):
            p.sections.append(ProjectSection(name=n, sort=i))
    elif body.start == "template":
        t = get_or_404(db, ProjectTemplate, body.template_id or 0, "Nie znaleziono szablonu")
        missing = apply_template(db, p, t, body.template_scale)
        if missing:
            warnings.append("Brak zestawów w bibliotece: " + ", ".join(sorted(set(missing))))
        p.status = "in_progress"
    elif body.start == "project":
        src = load_project(db, body.source_project_id or 0)
        if src.currency != p.currency:
            raise HTTPException(422, "Projekt źródłowy ma inną walutę/rynek – ceny nie są przenoszone między "
                                     "rynkami")
        data = project_to_dict(src)
        V.replace_content(p, data)
        # L-05: te same ustawienia kalkulacji co „Duplikuj” (narzuty, VAT, współczynniki, ekipa, treść oferty)
        V.apply_settings(p, data["project"])
        p.based_on_id = src.id
        p.status = "in_progress"
    audit(db, user, "create", "project", p.id, project_id=p.id, start=body.start)
    out = commit_full(db, p)
    out["warnings_on_create"] = warnings
    return out


@router.get("/projects/{pid}")
def get_project(pid: int, _: User = Depends(current_user), db: Session = Depends(get_db)):
    p = load_project(db, pid, include_deleted=True)
    return project_full(db, p, persist=False)  # GET nie zapisuje (M-16); sumy odświeżają zmiany


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=300)
    client_id: int | None = None
    investment_address: str | None = None
    object_type: str | None = None
    installation_type: str | None = None
    area_m2: L.Area | None = None
    floors: int | None = None
    vat_rate: Decimal | None = Field(default=None, ge=0, le=100)
    deadline: date | None = Field(default=None, ge=date(2000, 1, 1), le=date(2100, 12, 31))
    responsible_id: int | None = None
    notes: str | None = None
    method: Literal["detailed", "simplified", "lump_sum", "unit_price", "individual"] | None = None
    lump_sum_net: Decimal | None = Field(default=None, ge=0, le=L.MONEY_MAX)
    surcharges: list[SurchargeIn] | None = None
    level_factors: dict[str, L.Factor] | None = None  # M-04: tylko dodatnie, maks. 10
    condition_factors: dict[str, L.Factor] | None = None
    default_level: str | None = None
    conditions: list[str] | None = None
    crew_size: int | None = Field(default=None, ge=1, le=100)
    hours_per_day: Decimal | None = Field(default=None, gt=0, le=24)
    productivity: Decimal | None = Field(default=None, gt=0, le=5)
    deadline_days: Decimal | None = Field(default=None, ge=0, le=L.DAYS_MAX)
    preferred_supplier_id: int | None = None
    offer_language: Literal["pl", "de"] | None = None
    execution_time: str | None = None
    payment_terms: str | None = None
    warranty_terms: str | None = None
    exclusions: str | None = None
    offer_notes: str | None = None
    scope_description: str | None = None
    variant_name: str | None = Field(default=None, max_length=100)

    _name = field_validator("name")(_clean_name)


def _check_variant_name(db: Session, group: str | None, name: str, exclude_id: int | None = None) -> None:
    """Nazwy wariantów w jednej grupie muszą być różne (bez względu na wielkość liter)."""
    if not group or not name.strip():
        return
    taken = db.scalars(select(Project.variant_name).where(Project.variant_group == group,
                                                          Project.deleted_at.is_(None),
                                                          Project.id != (exclude_id or 0))).all()
    if name.strip().casefold() in {(t or "").strip().casefold() for t in taken}:
        raise HTTPException(409, f"Wariant „{name.strip()}” już istnieje w tej grupie – wybierz inną nazwę wariantu.")


@router.patch("/projects/{pid}")
def update_project(pid: int, body: ProjectUpdate, user: User = Depends(editor), db: Session = Depends(get_db)):
    p = load_project(db, pid)
    data = body.model_dump(exclude_unset=True)
    if "surcharges" in data:
        data["surcharges"] = validate_surcharges(body.surcharges or [])
    for k in ("level_factors", "condition_factors"):
        if k in data and data[k] is not None:
            data[k] = {kk: str(v) for kk, v in data[k].items()}
    if "client_id" in data and data["client_id"]:
        get_or_404(db, Client, data["client_id"], "Nie znaleziono klienta")
    if data.get("preferred_supplier_id"):
        get_or_404(db, Supplier, data["preferred_supplier_id"], "Nie znaleziono dostawcy")
    if data.get("responsible_id"):
        _require_member(db, data["responsible_id"])
    if data.get("offer_language") and data["offer_language"] != p.offer_language:
        M.require_language(data["offer_language"])
    if data.get("variant_name") is not None:
        data["variant_name"] = data["variant_name"].strip()
        if data["variant_name"] != p.variant_name:
            _check_variant_name(db, p.variant_group, data["variant_name"], p.id)
    changed = {}
    for k, v in data.items():
        old = getattr(p, k)
        if old != v:
            changed[k] = {"old": str(old) if old is not None else None, "new": str(v) if v is not None else None}
        setattr(p, k, v)
    touch(db, p, user, "update", fields=changed)
    return commit_full(db, p)


class StatusIn(BaseModel):
    status: str


@router.post("/projects/{pid}/status")
def set_status(pid: int, body: StatusIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    if body.status not in PROJECT_STATUSES:
        raise HTTPException(422, "Nieznany status")
    p = load_project(db, pid)
    old = p.status
    p.status = body.status
    if body.status in ("accepted", "in_execution", "completed", "rejected", "archived", "new"):
        p.reopened_from = None  # wyszedł z fazy ponownej wyceny
    touch(db, p, user, "status", old=old, new=body.status)
    return commit_full(db, p)


class ReopenIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


@router.post("/projects/{pid}/reopen")
def reopen_project(pid: int, body: ReopenIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    """„Wróć do wyceny” (E5-03, H-3): projekt po wysłaniu oferty wraca do statusu „w trakcie wyceny”.
    Wysłane oferty i zatwierdzone wersje zostają nietknięte; powód trafia do historii projektu."""
    p = load_project(db, pid)
    if p.status not in LOCKED_STATUSES:
        raise HTTPException(409, "Projekt nie jest zablokowany – można go edytować")
    old = p.status
    allow_reopen(db)
    p.status = "in_progress"
    p.reopened_from = old  # panel nadal liczy zlecenie jako zaakceptowane/w realizacji (trwa budowa, nowa oferta)
    touch(db, p, user, "reopen", old=old, new=p.status, reason=body.reason.strip())
    return commit_full(db, p)


@router.delete("/projects/{pid}")
def delete_project(pid: int, confirm_sent_offers: bool = False, user: User = Depends(editor),
                   db: Session = Depends(get_db)):
    """Usunięcie miękkie – projekt trafia do kosza i można go przywrócić. Projekt z wysłaną lub zaakceptowaną
    ofertą wymaga potwierdzenia (confirm_sent_offers=true) – jego oferty znikają z list i panelu."""
    p = load_project(db, pid)
    if p.status in LOCKED_STATUSES and not confirm_sent_offers:
        n = db.scalar(select(func.count()).select_from(Offer).where(Offer.project_id == pid)) or 0
        raise HTTPException(409, f"Zlecenie {p.number} ma status „{STATUS_PL.get(p.status, p.status)}” i {n} wystawionych ofert. "
                                 "Po przeniesieniu do kosza oferty znikną z listy ofert i panelu (dane zostaną "
                                 "zachowane i można je przywrócić). Potwierdź, jeśli na pewno chcesz je usunąć.",
                            headers={"X-Confirm-Required": "1"})
    p.deleted_at = datetime.now(timezone.utc)
    audit(db, user, "delete", "project", p.id, project_id=p.id)
    db.commit()
    return {"ok": True}


@router.post("/projects/{pid}/restore")
def restore_project(pid: int, user: User = Depends(editor), db: Session = Depends(get_db)):
    p = load_project(db, pid, include_deleted=True)
    p.deleted_at = None
    audit(db, user, "restore", "project", p.id, project_id=p.id)
    db.commit()
    return {"ok": True}


class DuplicateIn(BaseModel):
    name: str | None = None
    variant_name: str | None = None  # jeśli podane: tworzy wariant (ekonomiczny / standard / premium)


@router.post("/projects/{pid}/duplicate")
def duplicate_project(pid: int, body: DuplicateIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    src = load_project(db, pid)
    M.require_market(src.country)
    if body.variant_name:
        body.variant_name = body.variant_name.strip()
        # nazwa wariantu musi być wolna w grupie; projekt bez grupy dostaje wariant „Standard”
        if src.variant_group:
            _check_variant_name(db, src.variant_group, body.variant_name)
        elif body.variant_name.casefold() == (src.variant_name or "Standard").strip().casefold():
            raise HTTPException(409, f"Wariant „{body.variant_name}” już istnieje w tej grupie – wybierz inną "
                                     "nazwę wariantu.")
    data = project_to_dict(src)
    c = company(db)
    p = Project(number=next_number(db, c.project_number_prefix or "W"),
                name=body.name or (f"{src.name} – {body.variant_name}" if body.variant_name else f"{src.name} (kopia)"),
                client_id=src.client_id, country=src.country, currency=src.currency,
                investment_address=src.investment_address, object_type=src.object_type,
                installation_type=src.installation_type, area_m2=src.area_m2, floors=src.floors,
                deadline=src.deadline, notes=src.notes, responsible_id=user.id, based_on_id=src.id,
                preferred_supplier_id=src.preferred_supplier_id, status="in_progress")
    V.apply_settings(p, data["project"])
    if body.variant_name:
        if not src.variant_group:
            src.variant_group = src.number
            if not src.variant_name:
                src.variant_name = "Standard"
        p.variant_group = src.variant_group
        p.variant_name = body.variant_name
    db.add(p)
    db.flush()
    V.replace_content(p, data)
    audit(db, user, "duplicate", "project", p.id, project_id=p.id, source=src.number)
    return commit_full(db, p)


@router.get("/projects/{pid}/variants")
def variants(pid: int, _: User = Depends(current_user), db: Session = Depends(get_db)):
    p = load_project(db, pid)
    if not p.variant_group:
        return []
    rows = db.scalars(select(Project).where(Project.variant_group == p.variant_group,
                                            Project.deleted_at.is_(None)).order_by(Project.id)).all()
    out = []
    for v in rows:
        full = load_project(db, v.id)
        _, rj = calculate_project(full)
        out.append({"id": v.id, "number": v.number, "name": v.name, "variant_name": v.variant_name,
                    "net": rj["net"], "gross": rj["gross"], "margin": rj["margin"], "margin_pct": rj["margin_pct"],
                    "costs": rj["costs"], "labor_hours": rj["labor_hours"]})
    return out


# ---------- sekcje ----------


class SectionIn(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    difficulty_level: str | None = None
    conditions: list[str] = []

    _name = field_validator("name")(_clean_name)


@router.post("/projects/{pid}/sections")
def add_section(pid: int, body: SectionIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    p = load_project(db, pid)
    p.sections.append(ProjectSection(name=body.name, sort=len(p.sections), difficulty_level=body.difficulty_level,
                                     conditions=body.conditions))
    touch(db, p, user, "add_section", name=body.name)
    return commit_full(db, p)


GONE_MSG = ("Tej pozycji lub sekcji już nie ma – projekt został zmieniony (np. przywrócono wersję albo ktoś ją "
            "usunął w innej karcie). Odśwież stronę, żeby zobaczyć aktualny stan.")


def _gone(db: Session, model, id_):
    obj = db.get(model, id_)
    if obj is None:
        raise HTTPException(404, GONE_MSG, headers={"X-Conflict": "rev"})  # 404 jak dotąd; UI odświeża projekt
    return obj


def _section(db: Session, sid: int) -> tuple[Project, ProjectSection]:
    s = _gone(db, ProjectSection, sid)
    return load_project(db, s.project_id), s


@router.put("/sections/{sid}")
def update_section(sid: int, body: SectionIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    p, s = _section(db, sid)
    s.name, s.difficulty_level, s.conditions = body.name, body.difficulty_level, body.conditions
    touch(db, p, user, "update_section", "section", sid, name=body.name)
    return commit_full(db, p, {sid})


@router.delete("/sections/{sid}")
def delete_section(sid: int, user: User = Depends(editor), db: Session = Depends(get_db)):
    p, s = _section(db, sid)
    if s.items:
        V.create_version(db, p, f"Automatyczna kopia przed usunięciem sekcji „{s.name}”", user.id)
    p.sections.remove(s)
    touch(db, p, user, "delete_section", "section", sid, name=s.name, items=len(s.items))
    return commit_full(db, p)


class ReorderIn(BaseModel):
    ids: list[int]


@router.post("/projects/{pid}/sections/reorder")
def reorder_sections(pid: int, body: ReorderIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    p = load_project(db, pid)
    _require_subset(body.ids, {s.id for s in p.sections}, "Sekcje spoza projektu")
    pos = {i: n for n, i in enumerate(body.ids)}
    for s in p.sections:
        s.sort = pos.get(s.id, len(pos) + s.sort)
    touch(db, p, user, "reorder_sections")
    return commit_full(db, p)


# ---------- pozycje ----------


class ItemCreate(BaseModel):
    section_id: int
    source_type: Literal["assembly", "material", "labor", "manual"]
    source_id: int | None = None
    quantity: Decimal | None = Field(default=None, ge=0, le=L.QTY_MAX)
    quantity_formula: str = ""
    name: str = ""
    unit: str = "szt"
    unit_cost: Decimal | None = Field(default=None, ge=0, le=L.PRICE_MAX)  # dla pozycji ręcznej (kalkulacja uproszczona)
    labor_hours: Decimal | None = Field(default=None, ge=0, le=L.HOURS_MAX)  # dla pozycji ręcznej
    fixed_unit_price: Decimal | None = Field(default=None, ge=0, le=L.PRICE_MAX)
    room: str = ""
    floor: str = ""
    building: str = ""
    stage: str = ""


def _check_qty(q: Decimal) -> Decimal:
    """Ilość jest zapisywana z dokładnością 0,0001 – mniejsza dodatnia wartość zniknęłaby po cichu (stałaby się 0)."""
    if q > 0 and q.quantize(Decimal("0.0001")) == 0:
        raise HTTPException(422, "Ilość jest za mała – najmniejsza dozwolona to 0,0001")
    return q


def _qty(q: Decimal | None, formula: str) -> Decimal:
    if formula:
        return _check_qty(eval_quantity(formula))
    return _check_qty(q) if q is not None else Decimal("1")


@router.post("/projects/{pid}/items")
def add_item(pid: int, body: ItemCreate, user: User = Depends(editor), db: Session = Depends(get_db)):
    p = load_project(db, pid)
    sec = next((s for s in p.sections if s.id == body.section_id), None)
    if sec is None:
        raise HTTPException(404, "Sekcja nie należy do projektu")
    qty = _qty(body.quantity, body.quantity_formula)
    if body.source_type == "assembly":
        a = db.scalar(select(Assembly).where(Assembly.id == body.source_id).options(
            selectinload(Assembly.materials).selectinload(AssemblyMaterial.material),
            selectinload(Assembly.labor).selectinload(AssemblyLabor.labor_norm), selectinload(Assembly.equipment)))
        if a is None:
            raise HTTPException(404, "Nie znaleziono zestawu")
        item = item_from_assembly(db, a, p, qty)
    elif body.source_type == "material":
        item = item_from_material(db, get_or_404(db, Material, body.source_id or 0, "Nie znaleziono materiału"),
                                  p, qty)
    elif body.source_type == "labor":
        item = item_from_labor(db, get_or_404(db, LaborNorm, body.source_id or 0, "Nie znaleziono czynności"),
                               p, qty)
    else:
        if not body.name:
            raise HTTPException(422, "Podaj nazwę pozycji")
        item = EstimateItem(name=body.name, unit=body.unit, quantity=qty, source_type="manual")
        if body.unit_cost:
            item.components.append(ItemComponent(kind="material", name=f"{body.name} – materiał", unit=body.unit,
                                                 qty_per_unit=Decimal("1"), unit_cost=body.unit_cost, sort=0))
        if body.labor_hours:
            rate_comp = None
            # stawka z rodzaju pracy "Elektryk" na rynku projektu
            from ..services.catalog import labor_rate

            rate, is_demo = labor_rate(db, "Elektryk", p)
            rate_comp = ItemComponent(kind="labor", name=f"{body.name} – robocizna", unit="h",
                                      qty_per_unit=Decimal("1"), norm_hours=body.labor_hours, unit_cost=rate,
                                      price_missing=rate == 0, price_is_demo=is_demo, trade_name="Elektryk", sort=1)
            item.components.append(rate_comp)
    if body.fixed_unit_price is not None:
        item.pricing_mode = "fixed_unit_price"
        item.fixed_unit_price = body.fixed_unit_price
    item.quantity_formula = body.quantity_formula
    item.room, item.floor, item.building, item.stage = body.room, body.floor, body.building, body.stage
    item.sort = len(sec.items)
    sec.items.append(item)
    db.flush()
    touch(db, p, user, "add_item", "item", item.id, name=item.name, quantity=str(qty), source=body.source_type)
    return commit_full(db, p, {sec.id})


class ItemUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=300)
    unit: str | None = None
    quantity: Decimal | None = Field(default=None, ge=0, le=L.QTY_MAX)
    quantity_formula: str | None = None
    pricing_mode: Literal["calculated", "fixed_unit_price"] | None = None
    fixed_unit_price: Decimal | None = Field(default=None, ge=0, le=L.PRICE_MAX)
    difficulty_level: str | None = None
    conditions: list[str] | None = None
    inherit_conditions: bool | None = None
    description: str | None = None
    notes: str | None = None
    building: str | None = None
    floor: str | None = None
    room: str | None = None
    stage: str | None = None
    drawing: str | None = None
    section_id: int | None = None
    sort: int | None = None

    _name = field_validator("name")(_clean_name)


def _item(db: Session, iid: int) -> tuple[Project, EstimateItem]:
    it = _gone(db, EstimateItem, iid)
    sec = db.get(ProjectSection, it.section_id)
    p = load_project(db, sec.project_id)
    it = next(i for s in p.sections for i in s.items if i.id == iid)
    return p, it


@router.patch("/items/{iid}")
def update_item(iid: int, body: ItemUpdate, user: User = Depends(editor), db: Session = Depends(get_db)):
    p, it = _item(db, iid)
    data = body.model_dump(exclude_unset=True)
    if data.get("quantity_formula"):
        data["quantity"] = _check_qty(eval_quantity(data["quantity_formula"]))
    elif "quantity" in data and "quantity_formula" not in data:
        if data["quantity"] is not None:
            _check_qty(data["quantity"])
        data["quantity_formula"] = ""
    if data.get("pricing_mode") == "fixed_unit_price" and it.fixed_unit_price is None \
            and "fixed_unit_price" not in data:
        # przełączenie na ręczną cenę nie zeruje wartości pozycji – zaczynamy od dotychczasowej ceny jednostkowej
        _, rj = calculate_project(p)
        cur = next((x for s_ in rj["sections"] for x in s_["items"] if x["id"] == str(iid)), None)
        if cur is not None:
            data["fixed_unit_price"] = Decimal(cur["unit_price"])
    if "section_id" in data:
        new_sec = next((s for s in p.sections if s.id == data["section_id"]), None)
        if new_sec is None:
            raise HTTPException(404, "Sekcja nie należy do projektu")
    changed = {}
    touched_sections = {it.section_id}
    for k, v in data.items():
        old = getattr(it, k)
        if old != v:
            changed[k] = {"old": str(old) if old is not None else None, "new": str(v) if v is not None else None}
        setattr(it, k, v)
    touched_sections.add(it.section_id)
    touch(db, p, user, "update_item", "item", iid, name=it.name, fields=changed)
    return commit_full(db, p, touched_sections)


@router.delete("/items/{iid}")
def delete_item(iid: int, user: User = Depends(editor), db: Session = Depends(get_db)):
    p, it = _item(db, iid)
    sec = next(s for s in p.sections if s.id == it.section_id)
    # pełne dane usuniętej pozycji zostają w dzienniku zmian (można je odtworzyć)
    data = next(x for s in project_to_dict(p)["sections"] for x in s["items"] if x["id"] == iid)
    sec.items.remove(it)
    touch(db, p, user, "delete_item", "item", iid, name=it.name, quantity=str(it.quantity), section=sec.name,
          item_data=data)
    return commit_full(db, p, {sec.id})


class CopyItemsIn(BaseModel):
    item_ids: list[int]
    target_project_id: int
    target_section_name: str | None = None  # domyślnie: sekcja o tej samej nazwie (tworzona w razie potrzeby)


@router.post("/projects/{pid}/copy-items")
def copy_items(pid: int, body: CopyItemsIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    src = load_project(db, pid)
    dst = load_project(db, body.target_project_id)
    if src.currency != dst.currency:
        raise HTTPException(422, "Projekty mają różne waluty – kopiowanie cen między rynkami jest zablokowane")
    data = project_to_dict(src)
    _require_subset(body.item_ids, {it["id"] for s in data["sections"] for it in s["items"]},
                    "Pozycje spoza projektu źródłowego")
    n = 0
    for s in data["sections"]:
        for it in s["items"]:
            if it["id"] not in body.item_ids:
                continue
            name = body.target_section_name or s["name"]
            sec = next((x for x in dst.sections if x.name == name), None)
            if sec is None:
                sec = ProjectSection(name=name, sort=len(dst.sections))
                dst.sections.append(sec)
            new = V.build_item(it)
            new.sort = len(sec.items)
            sec.items.append(new)
            n += 1
    touch(db, dst, user, "copy_items", source=src.number, count=n)
    return commit_full(db, dst)


# ---------- składniki pozycji ----------


class ComponentIn(BaseModel):
    kind: Literal["material", "labor", "equipment", "other"]
    material_id: int | None = None
    labor_norm_id: int | None = None
    name: str = ""
    unit: str = "szt"
    qty_per_unit: Decimal = Field(default=Decimal("1"), ge=0, le=L.QTY_MAX)
    waste_pct: Decimal = Field(default=Decimal("0"), ge=0, le=L.PCT_MAX)
    unit_cost: Decimal | None = Field(default=None, ge=0, le=L.PRICE_MAX)
    norm_hours: Decimal | None = Field(default=None, ge=0, le=L.HOURS_MAX)
    cost_component: Literal["T", "D"] = "D"


@router.post("/items/{iid}/components")
def add_component(iid: int, body: ComponentIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    p, it = _item(db, iid)
    sort = len(it.components)
    if body.kind == "material" and body.material_id:
        c = material_component(db, get_or_404(db, Material, body.material_id), p, body.qty_per_unit,
                               body.waste_pct, sort)
    elif body.kind == "labor" and body.labor_norm_id:
        c = labor_component(db, get_or_404(db, LaborNorm, body.labor_norm_id), p, body.qty_per_unit, sort)
    else:
        if not body.name:
            raise HTTPException(422, "Podaj nazwę składnika")
        c = ItemComponent(kind=body.kind, name=body.name, unit=body.unit, qty_per_unit=body.qty_per_unit,
                          waste_pct=body.waste_pct, unit_cost=body.unit_cost or 0,
                          norm_hours=body.norm_hours or 0, cost_component=body.cost_component, sort=sort)
        if body.kind == "labor":
            from ..services.catalog import labor_rate

            rate, is_demo = labor_rate(db, "Elektryk", p)
            c.trade_name = "Elektryk"
            c.unit_cost = body.unit_cost if body.unit_cost is not None else rate
            c.price_is_demo = is_demo and body.unit_cost is None
    it.components.append(c)
    touch(db, p, user, "add_component", "item", iid, name=c.name)
    return commit_full(db, p, {it.section_id})


class ComponentUpdate(BaseModel):
    name: str | None = None
    unit: str | None = None
    qty_per_unit: Decimal | None = Field(default=None, ge=0, le=L.QTY_MAX)
    waste_pct: Decimal | None = Field(default=None, ge=0, le=L.PCT_MAX)
    unit_cost: Decimal | None = Field(default=None, ge=0, le=L.PRICE_MAX)
    norm_hours: Decimal | None = Field(default=None, ge=0, le=L.HOURS_MAX)
    hours_by_level: dict[str, L.Hours] | None = None
    cost_component: Literal["T", "D"] | None = None


@router.patch("/components/{cid}")
def update_component(cid: int, body: ComponentUpdate, user: User = Depends(editor), db: Session = Depends(get_db)):
    c = _gone(db, ItemComponent, cid)
    p, it = _item(db, c.item_id)
    c = next(x for x in it.components if x.id == cid)
    data = body.model_dump(exclude_unset=True)
    if "hours_by_level" in data and data["hours_by_level"] is not None:
        data["hours_by_level"] = {k: str(v) for k, v in data["hours_by_level"].items()}
    changed = {}
    for k, v in data.items():
        old = getattr(c, k)
        if old != v:
            changed[k] = {"old": str(old), "new": str(v)}
        setattr(c, k, v)
    if "unit_cost" in data:
        c.price_missing = False
        c.price_is_demo = False
        c.supplier_name = c.supplier_name + " (ręcznie)" if c.supplier_name and "(ręcznie)" not in c.supplier_name \
            else (c.supplier_name or "ręcznie")
        c.price_date = datetime.now(timezone.utc)
    touch(db, p, user, "update_component", "component", cid, item=it.name, name=c.name, fields=changed)
    return commit_full(db, p, {it.section_id})


@router.delete("/components/{cid}")
def delete_component(cid: int, user: User = Depends(editor), db: Session = Depends(get_db)):
    c = _gone(db, ItemComponent, cid)
    p, it = _item(db, c.item_id)
    c = next(x for x in it.components if x.id == cid)
    it.components.remove(c)
    touch(db, p, user, "delete_component", "component", cid, item=it.name, name=c.name)
    return commit_full(db, p, {it.section_id})


# ---------- ceny, wersje, historia ----------


class RefreshIn(BaseModel):
    item_ids: list[int] | None = None


@router.post("/projects/{pid}/refresh-prices")
def refresh(pid: int, body: RefreshIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    """Świadoma aktualizacja cen z bazy. Przed zmianą zapisywana jest wersja (można wrócić)."""
    p = load_project(db, pid)
    if p.status in LOCKED_STATUSES:  # także gdy ceny się nie zmieniły – jasna odpowiedź zamiast pustej operacji
        raise LockedError(LOCKED_MSG.format(status=p.status))
    if body.item_ids:
        _require_subset(body.item_ids, {it.id for s in p.sections for it in s.items}, "Pozycje spoza projektu")
    V.create_version(db, p, "Automatyczna kopia przed aktualizacją cen", user.id)
    changes = refresh_prices(db, p, set(body.item_ids) if body.item_ids else None)
    touch(db, p, user, "refresh_prices", changes=len(changes))
    out = commit_full(db, p)
    out["price_changes"] = changes
    return out


class VersionIn(BaseModel):
    label: str = ""


@router.post("/projects/{pid}/versions")
def create_version(pid: int, body: VersionIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    p = load_project(db, pid)
    # idempotencja: podwójne kliknięcie „Zapisz wersję” (ta sama treść i etykieta w ciągu 15 s) nie tworzy duplikatu
    last = db.scalars(select(ProjectVersion).where(ProjectVersion.project_id == p.id)
                      .order_by(ProjectVersion.number.desc()).limit(1)).first()
    if last is not None and V.is_same_snapshot(last, p, body.label):
        return commit_full(db, p)
    v = V.create_version(db, p, body.label, user.id)
    touch(db, p, user, "create_version", "version", v.id, number=v.number, label=v.label)
    return commit_full(db, p)


@router.get("/versions/{vid}")
def get_version(vid: int, _: User = Depends(current_user), db: Session = Depends(get_db)):
    v = get_or_404(db, ProjectVersion, vid, "Nie znaleziono wersji")
    from ..services.estimate import calculate_data

    _, rj = calculate_data(v.data)
    # Sumy zapisane przy tworzeniu wersji są wiążące; przeliczenie dzisiejszym silnikiem tylko do porównania.
    from ..services.estimate import summary

    recalculated = summary(rj)
    return {"id": v.id, "number": v.number, "label": v.label, "created_at": v.created_at.isoformat(),
            "status": v.status, "approved_at": v.approved_at.isoformat() if v.approved_at else None,
            "data": v.data, "calculation": rj, "totals": v.totals,
            "recalculation_differs": {k: recalculated.get(k) for k in v.totals if recalculated.get(k) != v.totals[k]}}


@router.post("/versions/{vid}/approve")
def approve_version(vid: int, user: User = Depends(editor), db: Session = Depends(get_db)):
    """Zatwierdzenie wersji (E5-03): od tej chwili tylko do odczytu – zmiana lub usunięcie odrzucane w aplikacji
    i w bazie. Wystawienie oferty zatwierdza jej wersję automatycznie."""
    v = get_or_404(db, ProjectVersion, vid, "Nie znaleziono wersji")
    p = load_project(db, v.project_id, include_deleted=True)
    if v.status == "approved":
        raise HTTPException(409, f"Wersja {v.number} jest już zatwierdzona")
    V.approve(v, user.id)
    touch(db, p, user, "approve_version", "version", v.id, number=v.number)
    return commit_full(db, p)


@router.post("/versions/{vid}/restore")
def restore_version(vid: int, user: User = Depends(editor), db: Session = Depends(get_db)):
    v = get_or_404(db, ProjectVersion, vid, "Nie znaleziono wersji")
    p = load_project(db, v.project_id)
    V.restore_version(db, p, v, user.id)
    touch(db, p, user, "restore_version", "version", vid, number=v.number)
    return commit_full(db, p)


@router.get("/projects/{pid}/compare")
def compare(pid: int, a: str, b: str = "current", _: User = Depends(current_user), db: Session = Depends(get_db)):
    """Porównanie dwóch wersji (id wersji lub 'current')."""
    p = load_project(db, pid)

    def data(ref: str) -> dict:
        if ref == "current":
            return project_to_dict(p)
        if not ref.isdigit():
            raise HTTPException(422, "Nieprawidłowy identyfikator wersji (podaj numer wersji albo „current”)")
        v = get_or_404(db, ProjectVersion, int(ref), "Nie znaleziono wersji")
        if v.project_id != pid:
            raise HTTPException(400, "Wersja należy do innego projektu")
        return v.data

    return V.compare(data(a), data(b))


@router.get("/projects/{pid}/history")
def history(pid: int, _: User = Depends(current_user), db: Session = Depends(get_db)):
    load_project(db, pid, include_deleted=True)  # projekt innej firmy = 404, nie pusta lista
    rows = db.execute(select(AuditLog, User.name).outerjoin(User, User.id == AuditLog.user_id)
                      .where(AuditLog.project_id == pid).order_by(AuditLog.ts.desc()).limit(500)).all()
    return [{"ts": a.ts.isoformat(), "user": n, "action": a.action, "entity": a.entity, "entity_id": a.entity_id,
             "detail": a.detail} for a, n in rows]


# ---------- kalkulator przewodów ----------


class CableIn(BaseModel):
    section_id: int | None = None
    add_to_project: bool = False
    name: str = ""
    cable_material_id: int | None = None
    route_length: Decimal = Field(ge=0, le=L.QTY_MAX)
    runs: int = Field(default=1, ge=1, le=10_000)
    points: int = Field(default=0, ge=0, le=100_000)
    drop_per_point: Decimal = Field(default=Decimal("0"), ge=0, le=L.QTY_MAX)
    branches: int = Field(default=0, ge=0, le=100_000)
    branch_length: Decimal = Field(default=Decimal("0"), ge=0, le=L.QTY_MAX)
    end_allowance: Decimal = Field(default=Decimal("0"), ge=0, le=L.QTY_MAX)
    reserve_pct: Decimal = Field(default=Decimal("0"), ge=0, le=L.PCT_MAX)
    method: str = "podtynkowy"
    conduit_material_id: int | None = None
    tray_material_id: int | None = None
    fixing_material_id: int | None = None
    fixing_spacing: Decimal | None = Field(default=None, gt=0, le=L.QTY_MAX)
    conduit_reserve_pct: Decimal = Field(default=Decimal("0"), ge=0, le=L.PCT_MAX)
    cable_labor_norm_id: int | None = None  # układanie przewodu [m]
    route_labor_norm_id: int | None = None  # wykonanie trasy (peszel/koryto) [m]


METHOD_LABELS = {
    "podtynkowy": "podtynkowo",
    "natynkowy": "natynkowo",
    "rurki": "w rurkach",
    "peszle": "w peszlach",
    "koryta": "w korytach kablowych",
    "drabinki": "na drabinkach kablowych",
    "konstrukcje": "na konstrukcjach wsporczych",
}


@router.post("/projects/{pid}/cable-calculator")
def cable_calculator(pid: int, body: CableIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = load_project(db, pid)
    res = E.calculate_cable(E.CableInput(
        route_length=body.route_length, runs=body.runs, points=body.points, drop_per_point=body.drop_per_point,
        branches=body.branches, branch_length=body.branch_length, end_allowance=body.end_allowance,
        reserve_pct=body.reserve_pct, method=body.method, uses_conduit=bool(body.conduit_material_id),
        uses_tray=bool(body.tray_material_id), fixing_spacing=body.fixing_spacing if body.fixing_material_id else None,
        conduit_reserve_pct=body.conduit_reserve_pct))
    result = {"length_per_run": str(res.length_per_run), "cable_length": str(res.cable_length),
              "conduit_length": str(res.conduit_length), "tray_length": str(res.tray_length),
              "fixings": res.fixings, "terminations": res.terminations, "steps": res.steps}
    if not body.add_to_project:
        return {"result": result}
    if user.role_level == "viewer":
        raise HTTPException(403, "Brak uprawnień do edycji")
    sec = next((s for s in p.sections if s.id == body.section_id), None)
    if sec is None:
        raise HTTPException(404, "Wybierz sekcję projektu")
    if not body.cable_material_id:
        raise HTTPException(422, "Wybierz przewód z bazy materiałów")
    cable = get_or_404(db, Material, body.cable_material_id, "Nie znaleziono przewodu")
    label = METHOD_LABELS.get(body.method, body.method)
    item = EstimateItem(name=body.name or f"Trasa {label}: {cable.name}", unit="kpl", quantity=Decimal("1"),
                        source_type="cable", description="; ".join(res.steps))
    comps = [material_component(db, cable, p, res.cable_length, Decimal("0"), 0)]
    if body.conduit_material_id:
        comps.append(material_component(db, get_or_404(db, Material, body.conduit_material_id), p,
                                        res.conduit_length, Decimal("0"), 1))
    if body.tray_material_id:
        comps.append(material_component(db, get_or_404(db, Material, body.tray_material_id), p,
                                        res.tray_length, Decimal("0"), 2))
    check_ref(db, Material, body.fixing_material_id, "Nie znaleziono mocowania")  # także gdy 0 sztuk
    if body.fixing_material_id and res.fixings:
        comps.append(material_component(db, get_or_404(db, Material, body.fixing_material_id), p,
                                        Decimal(res.fixings), Decimal("0"), 3))
    if body.cable_labor_norm_id:
        comps.append(labor_component(db, get_or_404(db, LaborNorm, body.cable_labor_norm_id), p,
                                     res.cable_length, 4))
    if body.route_labor_norm_id:
        route_len = res.tray_length or res.conduit_length or body.route_length
        comps.append(labor_component(db, get_or_404(db, LaborNorm, body.route_labor_norm_id), p, route_len, 5))
    item.components.extend(comps)
    item.sort = len(sec.items)
    sec.items.append(item)
    db.flush()
    touch(db, p, user, "add_item", "item", item.id, name=item.name, source="cable", cable_m=str(res.cable_length))
    out = commit_full(db, p)
    out["cable_result"] = result
    return out


# ---------- kalkulator rozdzielnic ----------


class SwbDeviceIn(BaseModel):
    material_id: int
    quantity: int = Field(ge=1, le=100_000)
    modules: Decimal | None = Field(default=None, gt=0, le=L.QTY_MAX)


class SwitchboardIn(BaseModel):
    section_id: int | None = None
    add_to_project: bool = False
    name: str = "Rozdzielnica"
    enclosure_material_id: int | None = None
    rows: int = Field(ge=1, le=100)
    modules_per_row: int = Field(ge=1, le=200)
    reserve_pct: Decimal = Field(default=Decimal("20"), ge=0, le=L.PCT_MAX)
    devices: list[SwbDeviceIn]
    accessories: list[SwbDeviceIn] = []  # szyny, listwy, oznaczniki, przewody – bez modułów
    enclosure_labor_norm_id: int | None = None
    device_labor_norm_id: int | None = None


@router.post("/projects/{pid}/switchboard-calculator")
def switchboard_calculator(pid: int, body: SwitchboardIn, user: User = Depends(current_user),
                           db: Session = Depends(get_db)):
    p = load_project(db, pid)
    devs = []
    mats = {}
    for d in body.devices:
        m = get_or_404(db, Material, d.material_id, f"Nie znaleziono aparatu {d.material_id}")
        mats[d.material_id] = m
        mod = d.modules or m.modules
        if mod is None:
            raise HTTPException(422, f"Aparat '{m.name}' nie ma określonej liczby modułów")
        devs.append(E.SwitchboardDevice(m.name, d.quantity, mod))
    r = E.calculate_switchboard(E.SwitchboardInput(devs, body.rows, body.modules_per_row, body.reserve_pct))
    result = {"devices_count": r.devices_count, "modules_used": format(r.modules_used.normalize(), "f"),
              "modules_required": str(r.modules_required), "capacity_per_enclosure": r.capacity_per_enclosure,
              "enclosures": r.enclosures, "rows_used": r.rows_used, "occupancy_pct": str(r.occupancy_pct),
              "warnings": r.warnings,
              "disclaimer": "Kalkulacja ilościowo-kosztowa. Nie stanowi doboru zabezpieczeń ani projektu "
                            "elektrycznego – wymaga weryfikacji wg norm i dokumentacji projektowej."}
    if not body.add_to_project:
        return {"result": result}
    if user.role_level == "viewer":
        raise HTTPException(403, "Brak uprawnień do edycji")
    sec = next((s for s in p.sections if s.id == body.section_id), None)
    if sec is None:
        raise HTTPException(404, "Wybierz sekcję projektu")
    item = EstimateItem(name=body.name, unit="kpl", quantity=Decimal("1"), source_type="switchboard",
                        description=f"{r.modules_used} modułów, obudowa {body.rows}×{body.modules_per_row}, "
                                    f"{r.enclosures} szt.")
    sort = 0
    if body.enclosure_material_id:
        item.components.append(material_component(db, get_or_404(db, Material, body.enclosure_material_id), p,
                                                  Decimal(r.enclosures), Decimal("0"), sort))
        sort += 1
    for d in body.devices + body.accessories:
        m = mats.get(d.material_id) or get_or_404(db, Material, d.material_id)
        item.components.append(material_component(db, m, p, Decimal(d.quantity), Decimal("0"), sort))
        sort += 1
    if body.enclosure_labor_norm_id:
        item.components.append(labor_component(db, get_or_404(db, LaborNorm, body.enclosure_labor_norm_id), p,
                                               Decimal(r.enclosures), sort))
        sort += 1
    if body.device_labor_norm_id:
        item.components.append(labor_component(db, get_or_404(db, LaborNorm, body.device_labor_norm_id), p,
                                               Decimal(r.devices_count), sort))
    item.sort = len(sec.items)
    sec.items.append(item)
    db.flush()
    touch(db, p, user, "add_item", "item", item.id, name=item.name, source="switchboard")
    out = commit_full(db, p)
    out["switchboard_result"] = result
    return out


@router.get("/project-statuses")
def statuses(_: User = Depends(current_user)):
    return PROJECT_STATUSES
