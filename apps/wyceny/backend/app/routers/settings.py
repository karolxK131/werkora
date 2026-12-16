"""Ustawienia firmy, rynki, współczynniki trudności, stawki, klienci, dostawcy, szablony."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import limits as L
from ..auth import admin, audit, costs, current_user, editor
from .. import markets as M
from ..db import get_db
from ..engine import Surcharge
from ..engine.calc import _validate_surcharges
from ..models import (
    Client,
    CompanySettings,
    DifficultyFactor,
    LaborTrade,
    Market,
    Project,
    ProjectTemplate,
    SettingsChange,
    Supplier,
    User,
)
from .. import validators as V
from ..util import escape_like, get_or_404, to_dict

router = APIRouter(prefix="/api", tags=["ustawienia"])


# ---------- narzuty: walidacja wspólna ----------


class SurchargeIn(BaseModel):
    code: str = Field(min_length=1, max_length=10)
    name: str
    pct: L.SurchargePct
    base: list[str]
    kind: str = Field(default="profit", pattern="^(cost|profit)$")
    enabled: bool = True


def validate_surcharges(items: list[SurchargeIn]) -> list[dict]:
    try:
        _validate_surcharges([Surcharge(s.code, s.name, s.pct, tuple(s.base), s.kind, s.enabled) for s in items])
    except ValueError as e:
        raise HTTPException(422, str(e))
    return [{**s.model_dump(), "pct": str(s.pct)} for s in items]


SURCHARGE_PRESETS = {
    "wykonawczy": {
        "name": "Narzuty wykonawcze (osobno na kategorie)",
        "description": "Osobny narzut na materiały, robociznę i sprzęt. Wartości przykładowe – ustaw własne.",
        "surcharges": [
            {"code": "NM", "name": "Narzut na materiały", "pct": "20", "base": ["M"], "kind": "profit"},
            {"code": "NR", "name": "Narzut na robociznę", "pct": "35", "base": ["R"], "kind": "profit"},
            {"code": "NS", "name": "Narzut na sprzęt", "pct": "10", "base": ["S"], "kind": "profit"},
            {"code": "NT", "name": "Narzut na transport i koszty dodatkowe", "pct": "0", "base": ["T", "D"],
             "kind": "profit"},
        ],
    },
    "kosztorysowy_pl": {
        "name": "Kosztorys PL (Kz, Kp, Z)",
        "description": "Kz od M, Kp od R+S, Z od R+S+Kp – układ znany z kosztorysowania metodą szczegółową. "
                       "Wartości przykładowe – ustaw własne.",
        "surcharges": [
            {"code": "KZ", "name": "Koszty zakupu", "pct": "5", "base": ["M"], "kind": "cost"},
            {"code": "KP", "name": "Koszty pośrednie", "pct": "65", "base": ["R", "S"], "kind": "cost"},
            {"code": "Z", "name": "Zysk", "pct": "12", "base": ["R", "S", "KP"], "kind": "profit"},
        ],
    },
    "kp_rezerwa_marza": {
        "name": "Koszty pośrednie + rezerwa + marża końcowa",
        "description": "Kp i rezerwa od kosztów bezpośrednich, marża od całości. Wartości przykładowe.",
        "surcharges": [
            {"code": "KP", "name": "Koszty pośrednie", "pct": "10", "base": ["M", "R", "S", "T", "D"],
             "kind": "cost"},
            {"code": "REZ", "name": "Rezerwa na nieprzewidziane", "pct": "5", "base": ["M", "R", "S", "T", "D"],
             "kind": "cost"},
            {"code": "MK", "name": "Marża końcowa", "pct": "15",
             "base": ["M", "R", "S", "T", "D", "KP", "REZ"], "kind": "profit"},
        ],
    },
}


@router.get("/surcharge-presets")
def surcharge_presets(_: User = Depends(current_user)):
    return SURCHARGE_PRESETS


# ---------- firma ----------


def _company_defaults() -> dict:
    """Domyślne wartości kolumn (default=...) dla obiektu, który nie jest zapisywany w bazie."""
    out = {}
    for col in CompanySettings.__table__.columns:
        if col.name not in ("id", "default_surcharges", "logo") and col.default is not None and \
                not callable(col.default.arg):
            out[col.name] = col.default.arg
    return out


def company(db: Session) -> CompanySettings:
    """Ustawienia aktywnej firmy (filtr firmy – app/tenancy.py); tworzone przy pierwszym zapisie."""
    c = db.scalar(select(CompanySettings))
    if c is None:
        c = CompanySettings(default_surcharges=SURCHARGE_PRESETS["wykonawczy"]["surcharges"])
        db.add(c)
        db.flush()
    return c


class CompanyIn(BaseModel):
    name: str = Field(default="", max_length=200)
    address: str = Field(default="", max_length=500)
    tax_id: str = ""
    email: L.OptEmail = ""
    phone: str = ""
    website: str = ""
    bank_account: str = ""
    offer_color: str = Field(default="#1f4e79", pattern="^#[0-9a-fA-F]{6}$")
    offer_validity_days: int = Field(default=30, ge=1, le=365)
    offer_retention_years: int = Field(default=6, ge=1, le=30)  # E7-04b (J-3): zatrzymanie ofert zanonimizowanego klienta
    payment_terms: str = Field(default="", max_length=4000)
    warranty_terms: str = Field(default="", max_length=4000)
    exclusions: str = Field(default="", max_length=4000)
    offer_footer: str = Field(default="", max_length=200)  # drukowana w stopce każdej strony PDF
    signature_name: str = Field(default="", max_length=200)
    # prefiks numeru zlecenia (W/2026/001): litery, cyfry, „-” i „_”; bez „/” i znaków wieloznacznych
    project_number_prefix: str = Field(default="W", pattern=r"^[A-Za-z0-9_-]{1,10}$")
    default_surcharges: list[SurchargeIn] = []
    crew_size: int = Field(default=2, ge=1, le=100)
    hours_per_day: Decimal = Field(default=Decimal("8"), ge=1, le=24)

    _email = field_validator("email")(V.email)
    _phone = field_validator("phone")(V.phone)
    _website = field_validator("website")(V.website)
    _tax = field_validator("tax_id")(V.tax_id)
    _bank = field_validator("bank_account")(V.bank_account)


@router.get("/settings/company")
def get_company(_: User = Depends(current_user), db: Session = Depends(get_db)):
    # GET bez zapisu (M-16): brak ustawień = wartości domyślne, zapis dopiero przy PUT
    c = db.scalar(select(CompanySettings)) or CompanySettings(
        default_surcharges=SURCHARGE_PRESETS["wykonawczy"]["surcharges"], **_company_defaults())
    d = to_dict(c, exclude=("logo",))
    d["has_logo"] = c.logo is not None
    return d


@router.put("/settings/company")
@router.patch("/settings/company")
def put_company(body: CompanyIn, user: User = Depends(admin), db: Session = Depends(get_db)):
    """Częściowa aktualizacja: zmieniane są tylko pola przysłane w żądaniu (pominięte zostają bez zmian – np. stara
    karta z częścią pól nie kasuje numeru konta ani domyślnych narzutów)."""
    c = company(db)
    data = body.model_dump(exclude_unset=True)
    if "default_surcharges" in data:
        data["default_surcharges"] = validate_surcharges(body.default_surcharges)
    for k, v in data.items():
        setattr(c, k, v)
    audit(db, user, "update", "company_settings", c.id)
    db.commit()
    return get_company(user, db)


@router.post("/settings/company/logo")
async def upload_logo(file: UploadFile = File(...), user: User = Depends(admin), db: Session = Depends(get_db)):
    if file.content_type not in ("image/png", "image/jpeg"):
        raise HTTPException(422, "Logo musi być w formacie PNG lub JPG")
    data = await file.read()
    if len(data) > 2_000_000:
        raise HTTPException(422, "Logo może mieć maksymalnie 2 MB")
    # E7-01 (ASVS 5.2): treść musi zgadzać się z deklarowanym typem – nagłówek przeglądarki to nie dowód
    magic = {"image/png": b"\x89PNG\r\n\x1a\n", "image/jpeg": b"\xff\xd8\xff"}[file.content_type]
    if not data.startswith(magic):
        raise HTTPException(422, "Plik nie jest prawidłowym obrazem PNG lub JPG")
    # plik musi dać się odczytać jako obraz i mieć rozsądne wymiary (inaczej logo po cichu znika z oferty)
    try:
        import io

        from PIL import Image

        with Image.open(io.BytesIO(data)) as im:
            width, height = im.size
            im.load()
    except Exception as e:  # noqa: BLE001 – uszkodzony lub nieobsługiwany obraz
        raise HTTPException(422, "Plik logo jest uszkodzony albo nie da się go odczytać jako obraz PNG/JPG") from e
    if width * height > 25_000_000 or max(width, height) > 6000:
        raise HTTPException(422, f"Logo ma za duże wymiary ({width}×{height} px) – użyj obrazu do 6000 px "
                                 "z dłuższego boku")
    c = company(db)
    c.logo, c.logo_mime = data, file.content_type
    audit(db, user, "update_logo", "company_settings", c.id)
    db.commit()
    return {"ok": True}


@router.get("/settings/company/logo")
def get_logo(_: User = Depends(current_user), db: Session = Depends(get_db)):
    c = db.scalar(select(CompanySettings))
    if not c or not c.logo:
        raise HTTPException(404, "Brak logo")
    return Response(c.logo, media_type=c.logo_mime or "image/png")


# ---------- historia zmian ustawień (E5-07) ----------

HISTORY_ENTITIES = ("labor_trade", "difficulty_factor", "company_settings")


@router.get("/settings/history")
def settings_history(entity: str | None = None, entity_key: str | None = None, limit: int = Query(200, ge=1, le=1000),
                     _: User = Depends(costs), db: Session = Depends(get_db)):
    """Kto, kiedy i z jakiej wartości na jaką zmienił stawki, współczynniki i ustawienia firmy.
    Tylko role widzące koszty (stawki robocizny są kosztem – D-03)."""
    if entity is not None and entity not in HISTORY_ENTITIES:
        raise HTTPException(422, f"Nieznany rodzaj ustawień: {entity}")
    q = (select(SettingsChange, User.name).outerjoin(User, User.id == SettingsChange.changed_by)
         .order_by(SettingsChange.changed_at.desc(), SettingsChange.id.desc()).limit(max(1, min(limit, 1000))))
    if entity:
        q = q.where(SettingsChange.entity == entity)
    if entity_key:
        q = q.where(SettingsChange.entity_key == entity_key)
    return [{"id": c.id, "changed_at": c.changed_at.isoformat(), "user": n, "entity": c.entity,
             "entity_key": c.entity_key, "label": c.label, "action": c.action, "field": c.field,
             "old_value": c.old_value, "new_value": c.new_value} for c, n in db.execute(q).all()]


# ---------- rynki ----------


@router.get("/markets")
def markets(_: User = Depends(current_user), db: Session = Depends(get_db)):
    """Rynki dostępne dla użytkowników (ENABLED_MARKETS). Wyłączone rynki zostają w bazie."""
    return [to_dict(m) for m in db.scalars(select(Market).where(Market.code.in_(M.enabled_markets()))
                                           .order_by(Market.code))]


@router.get("/app-config")
def app_config(_: User = Depends(current_user)):
    return M.app_config()


# ---------- współczynniki trudności ----------


class FactorIn(BaseModel):
    code: str = Field(pattern="^[a-z0-9_]+$")
    name: str
    kind: str = Field(pattern="^(level|condition)$")
    multiplier: Decimal = Field(gt=0, le=10)
    sort: int = Field(default=0, ge=-1_000_000, le=1_000_000)


@router.get("/difficulty-factors")
def list_factors(_: User = Depends(current_user), db: Session = Depends(get_db)):
    return [to_dict(f) for f in db.scalars(select(DifficultyFactor).order_by(DifficultyFactor.kind,
                                                                            DifficultyFactor.sort))]


@router.put("/difficulty-factors/{code}")
def upsert_factor(code: str, body: FactorIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    if code != body.code:
        raise HTTPException(422, "Kod w adresie i w treści musi być taki sam")
    if code == "standard" and (body.multiplier != 1 or body.kind != "level"):
        raise HTTPException(409, "Poziom standardowy ma stały mnożnik 1 – nie można go zmienić")
    f = db.scalar(select(DifficultyFactor).where(DifficultyFactor.code == code))
    if f is None:
        f = DifficultyFactor(code=body.code)
        db.add(f)
    f.name, f.kind, f.multiplier, f.sort, f.is_demo = body.name, body.kind, body.multiplier, body.sort, False
    audit(db, user, "upsert", "difficulty_factor", None, code=code, multiplier=str(body.multiplier))
    db.commit()
    return to_dict(f)


@router.delete("/difficulty-factors/{code}")
def delete_factor(code: str, user: User = Depends(editor), db: Session = Depends(get_db)):
    f = db.scalar(select(DifficultyFactor).where(DifficultyFactor.code == code))
    if f is None:
        raise HTTPException(404, "Nie znaleziono")
    if f.code == "standard":
        raise HTTPException(400, "Poziomu standardowego nie można usunąć")
    db.delete(f)
    audit(db, user, "delete", "difficulty_factor", None, code=code)
    db.commit()
    return {"ok": True}


# ---------- stawki robocizny ----------


class TradeIn(BaseModel):
    name: str
    market: str = Field(pattern="^[A-Z]{2}$")
    currency: str = Field(pattern="^[A-Z]{3}$")
    hourly_rate: Decimal = Field(ge=0, le=L.PRICE_MAX)


@router.get("/labor-trades")
def list_trades(_: User = Depends(current_user), db: Session = Depends(get_db)):
    return [to_dict(t) for t in db.scalars(select(LaborTrade).where(LaborTrade.market.in_(M.enabled_markets()))
                                           .order_by(LaborTrade.market, LaborTrade.name))]


@router.post("/labor-trades")
def create_trade(body: TradeIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    M.require_market(body.market)
    M.require_currency(body.currency)
    t = LaborTrade(**body.model_dump())
    db.add(t)
    db.flush()
    audit(db, user, "create", "labor_trade", t.id, **body.model_dump(mode="json"))
    db.commit()
    return to_dict(t)


@router.put("/labor-trades/{tid}")
def update_trade(tid: int, body: TradeIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    t = get_or_404(db, LaborTrade, tid)
    old = str(t.hourly_rate)
    for k, v in body.model_dump().items():
        setattr(t, k, v)
    t.is_demo = False
    audit(db, user, "update", "labor_trade", t.id, old_rate=old, new_rate=str(body.hourly_rate))
    db.commit()
    return to_dict(t)


# ---------- klienci ----------


class ClientIn(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    contact_person: str = Field(default="", max_length=200)
    email: L.OptEmail = ""
    phone: str = ""
    address: str = ""
    tax_id: str = ""
    notes: str = ""

    _name = field_validator("name")(V.name)
    _email = field_validator("email")(V.email)
    _phone = field_validator("phone")(V.phone)
    _tax = field_validator("tax_id")(V.tax_id)


@router.get("/clients")
def list_clients(q: str = "", _: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(Client).order_by(Client.name)
    if q:
        stmt = stmt.where(Client.name.ilike(f"%{escape_like(q)}%", escape="\\"))
    return [to_dict(c) for c in db.scalars(stmt)]


@router.post("/clients")
def create_client(body: ClientIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    # idempotencja: ten sam klient (nazwa, e-mail, NIP, telefon) zapisany przed chwilą (podwójne kliknięcie
    # „Zapisz”) nie tworzy duplikatu – zwracamy istniejący rekord
    recent = db.scalar(select(Client).where(
        Client.name == body.name, Client.email == body.email, Client.tax_id == body.tax_id,
        Client.phone == body.phone, Client.created_at > datetime.now(timezone.utc) - timedelta(seconds=15)))
    if recent is not None:
        return to_dict(recent)
    c = Client(**body.model_dump())
    db.add(c)
    db.flush()
    audit(db, user, "create", "client", c.id, name=c.name)
    db.commit()
    return to_dict(c)


@router.put("/clients/{cid}")
def update_client(cid: int, body: ClientIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    c = get_or_404(db, Client, cid)
    if c.anonymized_at is not None:
        raise HTTPException(409, "Klient został zanonimizowany na wniosek – jego danych nie uzupełnia się ponownie")
    for k, v in body.model_dump().items():
        setattr(c, k, v)
    audit(db, user, "update", "client", c.id)
    db.commit()
    return to_dict(c)


@router.delete("/clients/{cid}")
def delete_client(cid: int, user: User = Depends(editor), db: Session = Depends(get_db)):
    c = get_or_404(db, Client, cid)
    if db.scalar(select(Project.id).where(Project.client_id == cid).limit(1)):
        raise HTTPException(409, "Klient jest przypisany do projektów – nie można go usunąć")
    db.delete(c)
    audit(db, user, "delete", "client", cid)
    db.commit()
    return {"ok": True}


@router.get("/clients/{cid}/export")
def export_client_data(cid: int, user: User = Depends(admin), db: Session = Depends(get_db)):
    """Wszystkie dane klienta – ZIP z JSON i wysłanymi ofertami (prawo dostępu z RODO, E7-04b)."""
    from fastapi.responses import StreamingResponse
    import io

    from ..gdpr import export_client

    c = get_or_404(db, Client, cid)
    data = export_client(db, c)
    audit(db, user, "gdpr_export", "client", c.id)
    db.commit()
    return StreamingResponse(io.BytesIO(data), media_type="application/zip",
                             headers={"Content-Disposition": f'attachment; filename="dane-klienta-{c.id}.zip"'})


class AnonymizeIn(BaseModel):
    confirm_name: str


@router.post("/clients/{cid}/anonymize")
def anonymize_client_data(cid: int, body: AnonymizeIn, user: User = Depends(admin), db: Session = Depends(get_db)):
    """Anonimizacja na wniosek klienta (RODO, E7-04b, J-3) – nieodwracalna. Wymaga przepisania nazwy klienta."""
    from ..gdpr import anonymize_client

    c = get_or_404(db, Client, cid)
    if c.anonymized_at is not None:
        raise HTTPException(409, "Klient jest już zanonimizowany")
    if body.confirm_name.strip() != c.name.strip():
        raise HTTPException(400, "Wpisz dokładną nazwę klienta, aby potwierdzić")
    summary = anonymize_client(db, c)
    audit(db, user, "gdpr_anonymize", "client", c.id, **summary)
    db.commit()
    return {"ok": True, **summary}


# ---------- dostawcy ----------


class SupplierIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    contact: str = ""
    email: L.OptEmail = ""
    phone: str = ""
    country: str = Field(default="PL", pattern="^[A-Z]{2}$")
    currency: str = Field(default="PLN", pattern="^[A-Z]{3}$")
    discount_pct: Decimal = Field(default=Decimal("0"), ge=0, lt=100)
    terms: str = ""
    active: bool = True

    _name = field_validator("name")(V.name)
    _email = field_validator("email")(V.email)
    _phone = field_validator("phone")(V.phone)


@router.get("/suppliers")
def list_suppliers(_: User = Depends(current_user), db: Session = Depends(get_db)):
    return [to_dict(s) for s in db.scalars(select(Supplier).order_by(Supplier.name))]


@router.post("/suppliers")
def create_supplier(body: SupplierIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    M.require_market(body.country)
    M.require_currency(body.currency)
    if db.scalar(select(Supplier).where(func.lower(Supplier.name) == body.name.lower())):
        raise HTTPException(409, "Dostawca o tej nazwie już istnieje")
    s = Supplier(**body.model_dump())
    db.add(s)
    db.flush()
    audit(db, user, "create", "supplier", s.id, name=s.name)
    db.commit()
    return to_dict(s)


@router.put("/suppliers/{sid}")
def update_supplier(sid: int, body: SupplierIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    s = get_or_404(db, Supplier, sid)
    if body.country != s.country:
        M.require_market(body.country)
    if body.currency != s.currency:
        M.require_currency(body.currency)
    if db.scalar(select(Supplier.id).where(func.lower(Supplier.name) == body.name.lower(), Supplier.id != sid)):
        raise HTTPException(409, "Dostawca o tej nazwie już istnieje")
    for k, v in body.model_dump().items():
        setattr(s, k, v)
    audit(db, user, "update", "supplier", s.id)
    db.commit()
    return to_dict(s)


@router.delete("/suppliers/{sid}")
def delete_supplier(sid: int, user: User = Depends(editor), db: Session = Depends(get_db)):
    """Usunięcie dostawcy możliwe tylko, gdy nie ma żadnych cen ani projektów (inaczej: dezaktywuj)."""
    from ..models import MaterialPrice

    s = get_or_404(db, Supplier, sid)
    if db.scalar(select(MaterialPrice.id).where(MaterialPrice.supplier_id == sid).limit(1)) or \
            db.scalar(select(Project.id).where(Project.preferred_supplier_id == sid).limit(1)):
        raise HTTPException(409, "Dostawca ma ceny materiałów lub jest wybrany w projektach – nie można go usunąć. "
                                 "Odznacz „Aktywny”, żeby go ukryć.")
    db.delete(s)
    audit(db, user, "delete", "supplier", sid, name=s.name)
    db.commit()
    return {"ok": True}


# ---------- szablony projektów ----------


class TemplateItemIn(BaseModel):
    assembly: str
    quantity: Decimal = Field(ge=0, le=L.QTY_MAX)


class TemplateSectionIn(BaseModel):
    name: str
    items: list[TemplateItemIn] = []


class TemplateIn(BaseModel):
    name: str
    object_type: str = ""
    area_m2: L.Area | None = None
    description: str = ""
    sections: list[TemplateSectionIn]


def template_out(t: ProjectTemplate) -> dict:
    d = to_dict(t)
    return d


@router.get("/templates")
def list_templates(_: User = Depends(current_user), db: Session = Depends(get_db)):
    return [template_out(t) for t in db.scalars(select(ProjectTemplate).order_by(ProjectTemplate.area_m2,
                                                                                  ProjectTemplate.name))]


@router.post("/templates")
def create_template(body: TemplateIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    t = ProjectTemplate(name=body.name, object_type=body.object_type, area_m2=body.area_m2,
                        description=body.description,
                        data={"sections": [s.model_dump(mode="json") for s in body.sections]})
    db.add(t)
    db.flush()
    audit(db, user, "create", "template", t.id, name=t.name)
    db.commit()
    return template_out(t)


@router.put("/templates/{tid}")
def update_template(tid: int, body: TemplateIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    t = get_or_404(db, ProjectTemplate, tid)
    t.name, t.object_type, t.area_m2, t.description = body.name, body.object_type, body.area_m2, body.description
    t.data = {"sections": [s.model_dump(mode="json") for s in body.sections]}
    t.is_demo = False
    audit(db, user, "update", "template", t.id)
    db.commit()
    return template_out(t)


@router.delete("/templates/{tid}")
def delete_template(tid: int, user: User = Depends(editor), db: Session = Depends(get_db)):
    t = get_or_404(db, ProjectTemplate, tid)
    db.delete(t)
    audit(db, user, "delete", "template", tid, name=t.name)
    db.commit()
    return {"ok": True}
