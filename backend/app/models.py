"""Model danych (SQLAlchemy 2). Opis tabel: docs/ARCHITEKTURA.md, sekcja „Baza danych”."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    false,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now() -> datetime:
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """Znacznik czasu zawsze w UTC ze strefą (E1-08, M-05).

    SQLite nie przechowuje strefy: zapisujemy czas UTC, a przy odczycie dopisujemy UTC,
    więc API zwraca daty z offsetem (+00:00) i przeglądarka pokazuje właściwą godzinę.
    PostgreSQL (timestamptz) zwraca już daty ze strefą – wtedy tylko przeliczamy na UTC.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        value = value.astimezone(timezone.utc)
        return value.replace(tzinfo=None) if dialect.name == "sqlite" else value

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


# JSON: w PostgreSQL JSONB (etap 2, E2-01), w SQLite zwykły JSON (tekst).
JSONType = JSON().with_variant(JSONB(), "postgresql")

MONEY = Numeric(14, 2)
PRICE = Numeric(14, 4)
QTY = Numeric(14, 4)
PCT = Numeric(8, 4)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now, onupdate=now)


# ---------------- użytkownicy, firma ----------------


class User(Base, TimestampMixin):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(200), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20), default="estimator")  # admin / estimator / viewer
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Wymuszenie zmiany hasła przy następnym logowaniu (hasło startowe, reset przez administratora) – E1-05
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Wersja sesji: zwiększana przy zmianie/resecie hasła – unieważnia wcześniej wydane tokeny
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class CompanySettings(Base, TimestampMixin):
    __tablename__ = "company_settings"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(300), default="")
    address: Mapped[str] = mapped_column(Text, default="")
    tax_id: Mapped[str] = mapped_column(String(50), default="")
    email: Mapped[str] = mapped_column(String(200), default="")
    phone: Mapped[str] = mapped_column(String(50), default="")
    website: Mapped[str] = mapped_column(String(200), default="")
    bank_account: Mapped[str] = mapped_column(String(100), default="")
    logo: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    logo_mime: Mapped[str | None] = mapped_column(String(50), nullable=True)
    offer_color: Mapped[str] = mapped_column(String(10), default="#1f4e79")
    offer_validity_days: Mapped[int] = mapped_column(Integer, default=30)
    payment_terms: Mapped[str] = mapped_column(Text, default="")
    warranty_terms: Mapped[str] = mapped_column(Text, default="")
    exclusions: Mapped[str] = mapped_column(Text, default="")
    offer_footer: Mapped[str] = mapped_column(Text, default="")
    signature_name: Mapped[str] = mapped_column(String(200), default="")
    project_number_prefix: Mapped[str] = mapped_column(String(20), default="W")
    default_surcharges: Mapped[list] = mapped_column(JSONType, default=list)
    crew_size: Mapped[int] = mapped_column(Integer, default=2)
    hours_per_day: Mapped[Decimal] = mapped_column(PCT, default=Decimal("8"))


class Market(Base):
    """Rynek (kraj): waluta, stawki VAT. Ceny i stawki nie są przenoszone między rynkami."""

    __tablename__ = "markets"
    code: Mapped[str] = mapped_column(String(2), primary_key=True)  # PL, DE
    name: Mapped[str] = mapped_column(String(100))
    currency: Mapped[str] = mapped_column(String(3))
    default_vat: Mapped[Decimal] = mapped_column(PCT)
    vat_rates: Mapped[list] = mapped_column(JSONType, default=list)
    language: Mapped[str] = mapped_column(String(2), default="pl")


# ---------------- klienci ----------------


class Client(Base, TimestampMixin):
    __tablename__ = "clients"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(300))
    contact_person: Mapped[str] = mapped_column(String(200), default="")
    email: Mapped[str] = mapped_column(String(200), default="")
    phone: Mapped[str] = mapped_column(String(50), default="")
    address: Mapped[str] = mapped_column(Text, default="")
    tax_id: Mapped[str] = mapped_column(String(50), default="")
    notes: Mapped[str] = mapped_column(Text, default="")


# ---------------- dostawcy, materiały, ceny ----------------


class Supplier(Base, TimestampMixin):
    __tablename__ = "suppliers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    contact: Mapped[str] = mapped_column(Text, default="")
    email: Mapped[str] = mapped_column(String(200), default="")
    phone: Mapped[str] = mapped_column(String(50), default="")
    country: Mapped[str] = mapped_column(String(2), default="PL")
    currency: Mapped[str] = mapped_column(String(3), default="PLN")
    discount_pct: Mapped[Decimal] = mapped_column(PCT, default=Decimal("0"))
    terms: Mapped[str] = mapped_column(Text, default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Manufacturer(Base):
    __tablename__ = "manufacturers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)


class MaterialCategory(Base):
    __tablename__ = "material_categories"
    id: Mapped[int] = mapped_column(primary_key=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("material_categories.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(200))
    sort: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (UniqueConstraint("parent_id", "name"),)


class Material(Base, TimestampMixin):
    __tablename__ = "materials"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(300), index=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("material_categories.id"), nullable=True)
    unit: Mapped[str] = mapped_column(String(20), default="szt")
    manufacturer_id: Mapped[int | None] = mapped_column(ForeignKey("manufacturers.id"), nullable=True)
    catalog_no: Mapped[str] = mapped_column(String(100), default="")
    ean: Mapped[str] = mapped_column(String(20), default="")
    image_url: Mapped[str] = mapped_column(String(500), default="")
    vat_rate: Mapped[Decimal] = mapped_column(PCT, default=Decimal("23"))
    attributes: Mapped[dict] = mapped_column(JSONType, default=dict)  # np. typ, żyły, przekrój, materiał żyły
    modules: Mapped[Decimal | None] = mapped_column(PCT, nullable=True)  # szerokość aparatu (moduły TH35)
    description: Mapped[str] = mapped_column(Text, default="")
    archived: Mapped[bool] = mapped_column(Boolean, default=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    category: Mapped[MaterialCategory | None] = relationship()
    manufacturer: Mapped[Manufacturer | None] = relationship()
    prices: Mapped[list[MaterialPrice]] = relationship(
        back_populates="material", cascade="all, delete-orphan", order_by="MaterialPrice.valid_from.desc()"
    )


class MaterialPrice(Base):
    """Historia cen: tylko dopisywanie. Cena = produkt + dostawca + waluta + data."""

    __tablename__ = "material_prices"
    id: Mapped[int] = mapped_column(primary_key=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="CASCADE"), index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"))
    currency: Mapped[str] = mapped_column(String(3))
    list_price: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)
    purchase_price: Mapped[Decimal] = mapped_column(PRICE)
    sell_price: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)
    valid_from: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)
    source: Mapped[str] = mapped_column(String(50), default="manual")  # manual / import / demo
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    note: Mapped[str] = mapped_column(String(300), default="")
    __table_args__ = (
        CheckConstraint("purchase_price >= 0", name="ck_material_prices_purchase_price"),
        CheckConstraint("list_price >= 0", name="ck_material_prices_list_price"),
        CheckConstraint("sell_price >= 0", name="ck_material_prices_sell_price"),
    )

    material: Mapped[Material] = relationship(back_populates="prices")
    supplier: Mapped[Supplier] = relationship()


# ---------------- robocizna ----------------


class LaborTrade(Base, TimestampMixin):
    """Rodzaj pracy ze stawką godzinową, przypisany do rynku (kraj + waluta)."""

    __tablename__ = "labor_trades"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    market: Mapped[str] = mapped_column(String(2), default="PL")
    currency: Mapped[str] = mapped_column(String(3), default="PLN")
    hourly_rate: Mapped[Decimal] = mapped_column(PRICE, default=Decimal("0"))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (UniqueConstraint("name", "market"),
                      CheckConstraint("hourly_rate >= 0", name="ck_labor_trades_hourly_rate"))


class LaborNorm(Base, TimestampMixin):
    """Czynność / usługa z normą czasu."""

    __tablename__ = "labor_norms"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(300))
    category: Mapped[str] = mapped_column(String(100), default="")
    unit: Mapped[str] = mapped_column(String(20), default="szt")
    norm_hours: Mapped[Decimal] = mapped_column(QTY)  # standard
    hours_difficult: Mapped[Decimal | None] = mapped_column(QTY, nullable=True)
    hours_very_difficult: Mapped[Decimal | None] = mapped_column(QTY, nullable=True)
    trade_name: Mapped[str] = mapped_column(String(100), default="Elektryk")
    conditions_note: Mapped[str] = mapped_column(Text, default="")
    reference: Mapped[str] = mapped_column(String(100), default="")  # np. własne odniesienie do KNR (opis, bez danych KNR)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)


class DifficultyFactor(Base):
    __tablename__ = "difficulty_factors"
    code: Mapped[str] = mapped_column(String(50), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20))  # level / condition
    multiplier: Mapped[Decimal] = mapped_column(PCT)
    sort: Mapped[int] = mapped_column(Integer, default=0)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (CheckConstraint("multiplier > 0", name="ck_difficulty_factors_multiplier"),)


# ---------------- zestawy montażowe ----------------


class Assembly(Base, TimestampMixin):
    __tablename__ = "assemblies"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(300))
    category: Mapped[str] = mapped_column(String(100), default="")
    unit: Mapped[str] = mapped_column(String(20), default="szt")
    description: Mapped[str] = mapped_column(Text, default="")
    tools: Mapped[str] = mapped_column(Text, default="")  # wymagane narzędzia / sprzęt (opis)
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)

    materials: Mapped[list[AssemblyMaterial]] = relationship(
        cascade="all, delete-orphan", order_by="AssemblyMaterial.sort"
    )
    labor: Mapped[list[AssemblyLabor]] = relationship(cascade="all, delete-orphan", order_by="AssemblyLabor.sort")
    equipment: Mapped[list[AssemblyEquipment]] = relationship(
        cascade="all, delete-orphan", order_by="AssemblyEquipment.sort"
    )


class AssemblyMaterial(Base):
    __tablename__ = "assembly_materials"
    id: Mapped[int] = mapped_column(primary_key=True)
    assembly_id: Mapped[int] = mapped_column(ForeignKey("assemblies.id", ondelete="CASCADE"))
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"))
    quantity: Mapped[Decimal] = mapped_column(QTY)
    waste_pct: Mapped[Decimal] = mapped_column(PCT, default=Decimal("0"))
    sort: Mapped[int] = mapped_column(Integer, default=0)
    material: Mapped[Material] = relationship()


class AssemblyLabor(Base):
    __tablename__ = "assembly_labor"
    id: Mapped[int] = mapped_column(primary_key=True)
    assembly_id: Mapped[int] = mapped_column(ForeignKey("assemblies.id", ondelete="CASCADE"))
    labor_norm_id: Mapped[int] = mapped_column(ForeignKey("labor_norms.id"))
    quantity: Mapped[Decimal] = mapped_column(QTY, default=Decimal("1"))
    sort: Mapped[int] = mapped_column(Integer, default=0)
    labor_norm: Mapped[LaborNorm] = relationship()


class AssemblyEquipment(Base):
    __tablename__ = "assembly_equipment"
    id: Mapped[int] = mapped_column(primary_key=True)
    assembly_id: Mapped[int] = mapped_column(ForeignKey("assemblies.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(200))
    unit: Mapped[str] = mapped_column(String(20), default="mg")
    quantity: Mapped[Decimal] = mapped_column(QTY)
    unit_cost: Mapped[Decimal] = mapped_column(PRICE, default=Decimal("0"))
    currency: Mapped[str] = mapped_column(String(3), default="PLN")
    sort: Mapped[int] = mapped_column(Integer, default=0)


# ---------------- projekty ----------------

PROJECT_STATUSES = [
    "new",
    "in_progress",
    "ready",
    "sent",
    "awaiting",
    "accepted",
    "rejected",
    "in_execution",
    "completed",
    "archived",
]


class Project(Base, TimestampMixin):
    __tablename__ = "projects"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(300), index=True)
    client_id: Mapped[int | None] = mapped_column(ForeignKey("clients.id"), nullable=True)
    investment_address: Mapped[str] = mapped_column(Text, default="")
    object_type: Mapped[str] = mapped_column(String(100), default="")
    installation_type: Mapped[str] = mapped_column(String(200), default="")
    area_m2: Mapped[Decimal | None] = mapped_column(QTY, nullable=True)
    floors: Mapped[int | None] = mapped_column(Integer, nullable=True)
    country: Mapped[str] = mapped_column(String(2), default="PL")
    currency: Mapped[str] = mapped_column(String(3), default="PLN")
    vat_rate: Mapped[Decimal] = mapped_column(PCT, default=Decimal("23"))
    deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="new")
    responsible_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    # kalkulacja
    method: Mapped[str] = mapped_column(String(20), default="detailed")
    lump_sum_net: Mapped[Decimal | None] = mapped_column(MONEY, nullable=True)
    surcharges: Mapped[list] = mapped_column(JSONType, default=list)
    level_factors: Mapped[dict] = mapped_column(JSONType, default=dict)  # kopia z momentu utworzenia
    condition_factors: Mapped[dict] = mapped_column(JSONType, default=dict)
    default_level: Mapped[str] = mapped_column(String(50), default="standard")
    conditions: Mapped[list] = mapped_column(JSONType, default=list)
    crew_size: Mapped[int] = mapped_column(Integer, default=2)
    hours_per_day: Mapped[Decimal] = mapped_column(PCT, default=Decimal("8"))
    productivity: Mapped[Decimal] = mapped_column(PCT, default=Decimal("1"))
    deadline_days: Mapped[Decimal | None] = mapped_column(PCT, nullable=True)
    preferred_supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id"), nullable=True)
    # oferta
    offer_language: Mapped[str] = mapped_column(String(2), default="pl")
    execution_time: Mapped[str] = mapped_column(String(200), default="")
    payment_terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    warranty_terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    exclusions: Mapped[str | None] = mapped_column(Text, nullable=True)
    offer_notes: Mapped[str] = mapped_column(Text, default="")
    scope_description: Mapped[str] = mapped_column(Text, default="")
    # warianty (ekonomiczny / standard / premium)
    variant_group: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    variant_name: Mapped[str] = mapped_column(String(100), default="")
    based_on_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id"), nullable=True)
    # wynik ostatniego przeliczenia (cache do dashboardu i list; źródłem prawdy jest silnik)
    total_net: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    total_gross: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    total_cost: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    total_margin: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    total_hours: Mapped[Decimal] = mapped_column(QTY, default=Decimal("0"))
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (
        CheckConstraint("vat_rate >= 0 AND vat_rate <= 100", name="ck_projects_vat_rate"),
        CheckConstraint("lump_sum_net >= 0", name="ck_projects_lump_sum_net"),
        CheckConstraint("hours_per_day > 0", name="ck_projects_hours_per_day"),
        CheckConstraint("productivity > 0", name="ck_projects_productivity"),
    )

    client: Mapped[Client | None] = relationship()
    responsible: Mapped[User | None] = relationship()
    sections: Mapped[list[ProjectSection]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="ProjectSection.sort"
    )


class ProjectSection(Base):
    __tablename__ = "project_sections"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(300))
    sort: Mapped[int] = mapped_column(Integer, default=0)
    difficulty_level: Mapped[str | None] = mapped_column(String(50), nullable=True)
    conditions: Mapped[list] = mapped_column(JSONType, default=list)

    project: Mapped[Project] = relationship(back_populates="sections")
    items: Mapped[list[EstimateItem]] = relationship(
        back_populates="section", cascade="all, delete-orphan", order_by="EstimateItem.sort"
    )


class EstimateItem(Base, TimestampMixin):
    __tablename__ = "estimate_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    section_id: Mapped[int] = mapped_column(ForeignKey("project_sections.id", ondelete="CASCADE"), index=True)
    sort: Mapped[int] = mapped_column(Integer, default=0)
    name: Mapped[str] = mapped_column(String(300))
    unit: Mapped[str] = mapped_column(String(20), default="szt")
    quantity: Mapped[Decimal] = mapped_column(QTY, default=Decimal("1"))
    quantity_formula: Mapped[str] = mapped_column(String(200), default="")  # przedmiar, np. "2*3.5+4"
    pricing_mode: Mapped[str] = mapped_column(String(20), default="calculated")
    fixed_unit_price: Mapped[Decimal | None] = mapped_column(MONEY, nullable=True)
    difficulty_level: Mapped[str | None] = mapped_column(String(50), nullable=True)
    conditions: Mapped[list] = mapped_column(JSONType, default=list)
    inherit_conditions: Mapped[bool] = mapped_column(Boolean, default=True)
    source_type: Mapped[str] = mapped_column(String(20), default="manual")  # assembly/material/labor/manual/cable
    source_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_code: Mapped[str] = mapped_column(String(50), default="")
    source_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    description: Mapped[str] = mapped_column(Text, default="")  # opis dla klienta
    notes: Mapped[str] = mapped_column(Text, default="")  # notatka wewnętrzna
    # podział przedmiaru
    building: Mapped[str] = mapped_column(String(100), default="")
    floor: Mapped[str] = mapped_column(String(100), default="")
    room: Mapped[str] = mapped_column(String(100), default="")
    stage: Mapped[str] = mapped_column(String(100), default="")
    drawing: Mapped[str] = mapped_column(String(100), default="")
    __table_args__ = (
        CheckConstraint("quantity >= 0", name="ck_estimate_items_quantity"),
        CheckConstraint("fixed_unit_price >= 0", name="ck_estimate_items_fixed_unit_price"),
    )

    section: Mapped[ProjectSection] = relationship(back_populates="items")
    components: Mapped[list[ItemComponent]] = relationship(
        back_populates="item", cascade="all, delete-orphan", order_by="ItemComponent.sort"
    )


class ItemComponent(Base):
    """Kopia (snapshot) materiału/robocizny/sprzętu w pozycji kosztorysu.

    Zmiany w bibliotece nie wpływają na te dane. Odwołania material_id /
    labor_norm_id służą tylko do śledzenia pochodzenia i świadomej aktualizacji cen.
    """

    __tablename__ = "item_components"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("estimate_items.id", ondelete="CASCADE"), index=True)
    sort: Mapped[int] = mapped_column(Integer, default=0)
    kind: Mapped[str] = mapped_column(String(20))  # material / labor / equipment / other
    name: Mapped[str] = mapped_column(String(300))
    unit: Mapped[str] = mapped_column(String(20), default="szt")
    qty_per_unit: Mapped[Decimal] = mapped_column(QTY, default=Decimal("1"))
    waste_pct: Mapped[Decimal] = mapped_column(PCT, default=Decimal("0"))
    unit_cost: Mapped[Decimal] = mapped_column(PRICE, default=Decimal("0"))
    price_missing: Mapped[bool] = mapped_column(Boolean, default=False)
    price_date: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    supplier_name: Mapped[str] = mapped_column(String(200), default="")
    price_is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    material_id: Mapped[int | None] = mapped_column(ForeignKey("materials.id", ondelete="SET NULL"), nullable=True)
    catalog_no: Mapped[str] = mapped_column(String(100), default="")
    # robocizna
    labor_norm_id: Mapped[int | None] = mapped_column(
        ForeignKey("labor_norms.id", ondelete="SET NULL"), nullable=True
    )
    norm_hours: Mapped[Decimal] = mapped_column(QTY, default=Decimal("0"))
    hours_by_level: Mapped[dict] = mapped_column(JSONType, default=dict)
    trade_name: Mapped[str] = mapped_column(String(100), default="")
    __table_args__ = (
        CheckConstraint("qty_per_unit >= 0", name="ck_item_components_qty_per_unit"),
        CheckConstraint("waste_pct >= 0", name="ck_item_components_waste_pct"),
        CheckConstraint("unit_cost >= 0", name="ck_item_components_unit_cost"),
        CheckConstraint("norm_hours >= 0", name="ck_item_components_norm_hours"),
    )
    # koszty inne
    cost_component: Mapped[str] = mapped_column(String(1), default="D")  # T / D dla kind=other

    item: Mapped[EstimateItem] = relationship(back_populates="components")


class ProjectVersion(Base):
    __tablename__ = "project_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    data: Mapped[dict] = mapped_column(JSONType)  # pełny stan projektu
    totals: Mapped[dict] = mapped_column(JSONType)  # wynik silnika (podsumowanie)
    __table_args__ = (UniqueConstraint("project_id", "number"),)


class Offer(Base):
    __tablename__ = "offers"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("project_versions.id"))
    number: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(20))  # detailed / simple
    language: Mapped[str] = mapped_column(String(2), default="pl")
    currency: Mapped[str] = mapped_column(String(3))
    issued_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    net: Mapped[Decimal] = mapped_column(MONEY)
    gross: Mapped[Decimal] = mapped_column(MONEY)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    project: Mapped[Project] = relationship()
    __table_args__ = (UniqueConstraint("number", name="uq_offers_number"),)


class ProjectTemplate(Base, TimestampMixin):
    """Szablon projektu: sekcje + pozycje (kody zestawów i ilości). W pełni edytowalny."""

    __tablename__ = "project_templates"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    object_type: Mapped[str] = mapped_column(String(100), default="")
    area_m2: Mapped[Decimal | None] = mapped_column(QTY, nullable=True)
    description: Mapped[str] = mapped_column(Text, default="")
    data: Mapped[dict] = mapped_column(JSONType)  # {"sections":[{"name":..,"items":[{"assembly":code,"quantity":n}]}]}
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(UTCDateTime(), default=now, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(50))
    entity: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    project_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    detail: Mapped[dict] = mapped_column(JSONType, default=dict)
