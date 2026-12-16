"""Model danych (SQLAlchemy 2). Opis tabel: docs/ARCHITEKTURA.md, sekcja „Baza danych”."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    JSON,
    BigInteger,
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
    Uuid,
    false,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, declared_attr, mapped_column, relationship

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


class TenantMixin:
    """Dane należące do jednej firmy (etap 3). Filtr firmy i uzupełnianie tenant_id: app/tenancy.py."""

    @declared_attr
    def tenant_id(cls) -> Mapped[uuid.UUID]:
        return mapped_column(Uuid, ForeignKey("tenants.id"), index=True)


# ---------------- firmy (etap 3) ----------------

# member (Werkora, krok 2): członek firmy bez dostępu do Wycen – np. monter korzystający tylko z Czasu pracy
TENANT_ROLES = ("owner", "admin", "estimator", "employee", "member", "monter")


class Tenant(Base, TimestampMixin):
    """Firma korzystająca z aplikacji. Wszystkie dane biznesowe mają tenant_id."""

    __tablename__ = "tenants"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(20), default="active")  # active / suspended / deletion_pending
    # E7-07 (J-2): firma może wymagać drugiego składnika od wszystkich (Właściciel i Administrator – zawsze)
    require_mfa: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # E7-04c (J-4): wniosek o usunięcie firmy – po okresie karencji usunięcie poleceniem operatora
    deletion_requested_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    deletion_requested_by: Mapped[int | None] = mapped_column(Integer, nullable=True)


class TenantMember(Base, TimestampMixin):
    """Członkostwo konta w firmie z rolą (owner / admin / estimator / employee / member / monter).

    Rola jest jednocześnie rolą w firmie (owner/admin) i rolą w module Wyceny (estimator/employee/monter); member
    nie ma dostępu do Wycen. Role w pozostałych modułach Werkora: MemberModuleRole."""

    __tablename__ = "tenant_members"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tenants.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(20))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    tenant: Mapped[Tenant] = relationship()
    __table_args__ = (UniqueConstraint("tenant_id", "user_id", name="uq_tenant_members_tenant_user"),
                      CheckConstraint("role IN ('owner', 'admin', 'estimator', 'employee', 'member', 'monter')",
                                      name="ck_tenant_members_role"))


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
    # E7-07: TOTP (sekret zaszyfrowany – app/mfa.py); pending = w trakcie konfiguracji, przed potwierdzeniem kodem
    totp_secret: Mapped[str | None] = mapped_column(String(300), nullable=True)
    totp_pending_secret: Mapped[str | None] = mapped_column(String(300), nullable=True)
    totp_enabled_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    totp_last_step: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # E7-04d: konto usunięte (dane osobowe zanonimizowane, autorstwo w historii zostaje)
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


class UserSession(Base):
    """Sesja logowania po stronie serwera (etap 4a, E4-01, ADR-005). Tabela globalna (konto, nie firma).

    W przeglądarce: cookie HttpOnly z losowym tokenem; w bazie tylko jego skrót SHA-256. Wylogowanie =
    usunięcie wiersza. ``token_version`` z chwili logowania – zmiana hasła, roli lub dezaktywacja konta
    (zwiększenie User.token_version) unieważnia wszystkie sesje konta."""

    __tablename__ = "user_sessions"
    __table_args__ = (UniqueConstraint("token_hash", name="uq_user_sessions_token_hash"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64))
    csrf_token: Mapped[str] = mapped_column(String(64))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("tenants.id", ondelete="SET NULL"),
                                                        nullable=True)
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), index=True)
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)
    user_agent: Mapped[str] = mapped_column(String(200), default="")
    # E7-07: False = hasło poprawne, czeka na kod drugiego składnika (sesja nie daje dostępu do danych)
    mfa_ok: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())


class UserRecoveryCode(Base):
    """Kody zapasowe MFA (E7-07). W bazie tylko HMAC kodu; użyty kod ma used_at. Tabela globalna (konto)."""

    __tablename__ = "user_recovery_codes"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    used_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)


class LoginAttempt(Base):
    """Nieudane próby logowania – limit 5/min na konto i 20/min na adres (etap 4a, E4-03a).
    Tabela globalna; zamiast e-maila i adresu IP przechowywany jest skrót HMAC (dane osobowe)."""

    __tablename__ = "login_attempts"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(UTCDateTime(), default=now, index=True)
    account_key: Mapped[str] = mapped_column(String(64), index=True)
    ip_key: Mapped[str] = mapped_column(String(64), index=True)


class CompanySettings(TenantMixin, Base, TimestampMixin):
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
    # E7-04b/e (J-3): ile lat przechowywać wystawione oferty zanonimizowanego klienta (podstawa: roszczenia)
    offer_retention_years: Mapped[int] = mapped_column(Integer, default=6, server_default="6")
    __table_args__ = (UniqueConstraint("tenant_id", name="uq_company_settings_tenant"),)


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


class Client(TenantMixin, Base, TimestampMixin):
    __tablename__ = "clients"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(300))
    contact_person: Mapped[str] = mapped_column(String(200), default="")
    email: Mapped[str] = mapped_column(String(200), default="")
    phone: Mapped[str] = mapped_column(String(50), default="")
    address: Mapped[str] = mapped_column(Text, default="")
    tax_id: Mapped[str] = mapped_column(String(50), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    # E7-04b (J-3): klient zanonimizowany na wniosek; wystawione oferty zatrzymane do końca okresu przechowywania
    anonymized_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


# ---------------- dostawcy, materiały, ceny ----------------


class Supplier(TenantMixin, Base, TimestampMixin):
    __tablename__ = "suppliers"
    __table_args__ = (UniqueConstraint("tenant_id", "name", name="uq_suppliers_tenant_name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    contact: Mapped[str] = mapped_column(Text, default="")
    email: Mapped[str] = mapped_column(String(200), default="")
    phone: Mapped[str] = mapped_column(String(50), default="")
    country: Mapped[str] = mapped_column(String(2), default="PL")
    currency: Mapped[str] = mapped_column(String(3), default="PLN")
    discount_pct: Mapped[Decimal] = mapped_column(PCT, default=Decimal("0"))
    terms: Mapped[str] = mapped_column(Text, default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Manufacturer(TenantMixin, Base):
    __tablename__ = "manufacturers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    __table_args__ = (UniqueConstraint("tenant_id", "name", name="uq_manufacturers_tenant_name"),)


class MaterialCategory(TenantMixin, Base):
    __tablename__ = "material_categories"
    id: Mapped[int] = mapped_column(primary_key=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("material_categories.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(200))
    sort: Mapped[int] = mapped_column(Integer, default=0)
    catalog_ref: Mapped[str | None] = mapped_column(String(200), nullable=True)  # źródło w katalogu bazowym
    __table_args__ = (UniqueConstraint("tenant_id", "parent_id", "name", name="uq_material_categories_tenant_parent_name"),)


class Material(TenantMixin, Base, TimestampMixin):
    __tablename__ = "materials"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(50))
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
    catalog_ref: Mapped[str | None] = mapped_column(String(200), nullable=True)
    __table_args__ = (UniqueConstraint("tenant_id", "code", name="uq_materials_tenant_code"),)

    category: Mapped[MaterialCategory | None] = relationship()
    manufacturer: Mapped[Manufacturer | None] = relationship()
    prices: Mapped[list[MaterialPrice]] = relationship(
        back_populates="material", cascade="all, delete-orphan", order_by="MaterialPrice.valid_from.desc()"
    )


class MaterialPrice(TenantMixin, Base):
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


class LaborTrade(TenantMixin, Base, TimestampMixin):
    """Rodzaj pracy ze stawką godzinową, przypisany do rynku (kraj + waluta)."""

    __tablename__ = "labor_trades"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    market: Mapped[str] = mapped_column(String(2), default="PL")
    currency: Mapped[str] = mapped_column(String(3), default="PLN")
    hourly_rate: Mapped[Decimal] = mapped_column(PRICE, default=Decimal("0"))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (UniqueConstraint("tenant_id", "name", "market", name="uq_labor_trades_tenant_name_market"),
                      CheckConstraint("hourly_rate >= 0", name="ck_labor_trades_hourly_rate"))


class LaborNorm(TenantMixin, Base, TimestampMixin):
    """Czynność / usługa z normą czasu."""

    __tablename__ = "labor_norms"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(50))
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
    catalog_ref: Mapped[str | None] = mapped_column(String(200), nullable=True)
    __table_args__ = (UniqueConstraint("tenant_id", "code", name="uq_labor_norms_tenant_code"),)


class DifficultyFactor(TenantMixin, Base):
    __tablename__ = "difficulty_factors"
    # klucz: firma + kod (etap 3)
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tenants.id"), primary_key=True)
    code: Mapped[str] = mapped_column(String(50), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20))  # level / condition
    multiplier: Mapped[Decimal] = mapped_column(PCT)
    sort: Mapped[int] = mapped_column(Integer, default=0)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (CheckConstraint("multiplier > 0", name="ck_difficulty_factors_multiplier"),)


# ---------------- zestawy montażowe ----------------


class Assembly(TenantMixin, Base, TimestampMixin):
    __tablename__ = "assemblies"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(50))
    name: Mapped[str] = mapped_column(String(300))
    category: Mapped[str] = mapped_column(String(100), default="")
    unit: Mapped[str] = mapped_column(String(20), default="szt")
    description: Mapped[str] = mapped_column(Text, default="")
    tools: Mapped[str] = mapped_column(Text, default="")  # wymagane narzędzia / sprzęt (opis)
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)
    catalog_ref: Mapped[str | None] = mapped_column(String(200), nullable=True)
    __table_args__ = (UniqueConstraint("tenant_id", "code", name="uq_assemblies_tenant_code"),)

    materials: Mapped[list[AssemblyMaterial]] = relationship(
        cascade="all, delete-orphan", order_by="AssemblyMaterial.sort"
    )
    labor: Mapped[list[AssemblyLabor]] = relationship(cascade="all, delete-orphan", order_by="AssemblyLabor.sort")
    equipment: Mapped[list[AssemblyEquipment]] = relationship(
        cascade="all, delete-orphan", order_by="AssemblyEquipment.sort"
    )


class AssemblyVersion(TenantMixin, Base):
    """Skład zestawu w danej wersji (E5-04) – zapisywany przy utworzeniu i przy każdej zmianie zestawu
    (wersja zastępowana jest utrwalana tuż przed zmianą). Niezmienny (app/immutability.py)."""

    __tablename__ = "assembly_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    assembly_id: Mapped[int] = mapped_column(ForeignKey("assemblies.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    data: Mapped[dict] = mapped_column(JSONType)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    __table_args__ = (UniqueConstraint("assembly_id", "version", name="uq_assembly_versions_assembly_version"),)


class SettingsChange(TenantMixin, Base):
    """Historia zmian ustawień wpływających na wyceny (E5-07): stawki robocizny, współczynniki trudności,
    ustawienia firmy (narzuty domyślne, warunki, dane na ofercie). Zapisywana w tej samej transakcji co zmiana
    (app/settings_history.py), niezmienna (app/immutability.py)."""

    __tablename__ = "settings_changes"
    id: Mapped[int] = mapped_column(primary_key=True)
    entity: Mapped[str] = mapped_column(String(30))  # labor_trade / difficulty_factor / company_settings
    entity_key: Mapped[str] = mapped_column(String(100))  # id stawki, kod współczynnika, "firma"
    label: Mapped[str] = mapped_column(String(300), default="")
    action: Mapped[str] = mapped_column(String(10))  # create / update / delete
    field: Mapped[str | None] = mapped_column(String(50), nullable=True)
    old_value: Mapped[object | None] = mapped_column(JSONType, nullable=True)
    new_value: Mapped[object | None] = mapped_column(JSONType, nullable=True)
    changed_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now, index=True)
    changed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class AssemblyMaterial(TenantMixin, Base):
    __tablename__ = "assembly_materials"
    id: Mapped[int] = mapped_column(primary_key=True)
    assembly_id: Mapped[int] = mapped_column(ForeignKey("assemblies.id", ondelete="CASCADE"))
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"))
    quantity: Mapped[Decimal] = mapped_column(QTY)
    waste_pct: Mapped[Decimal] = mapped_column(PCT, default=Decimal("0"))
    sort: Mapped[int] = mapped_column(Integer, default=0)
    material: Mapped[Material] = relationship()


class AssemblyLabor(TenantMixin, Base):
    __tablename__ = "assembly_labor"
    id: Mapped[int] = mapped_column(primary_key=True)
    assembly_id: Mapped[int] = mapped_column(ForeignKey("assemblies.id", ondelete="CASCADE"))
    labor_norm_id: Mapped[int] = mapped_column(ForeignKey("labor_norms.id"))
    quantity: Mapped[Decimal] = mapped_column(QTY, default=Decimal("1"))
    sort: Mapped[int] = mapped_column(Integer, default=0)
    labor_norm: Mapped[LaborNorm] = relationship()


class AssemblyEquipment(TenantMixin, Base):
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


class Project(TenantMixin, Base, TimestampMixin):
    __tablename__ = "projects"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(50), index=True)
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
    # wersjonowanie optymistyczne (równoległa edycja w dwóch kartach) – zwiększane przy każdym zapisie
    rev: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    # status, z którego projekt wrócił do wyceny („Wróć do wyceny”) – do liczników panelu
    reopened_from: Mapped[str | None] = mapped_column(String(20), nullable=True)
    __table_args__ = (
        CheckConstraint("vat_rate >= 0 AND vat_rate <= 100", name="ck_projects_vat_rate"),
        CheckConstraint("lump_sum_net >= 0", name="ck_projects_lump_sum_net"),
        CheckConstraint("hours_per_day > 0", name="ck_projects_hours_per_day"),
        CheckConstraint("productivity > 0", name="ck_projects_productivity"),
        UniqueConstraint("tenant_id", "number", name="uq_projects_tenant_number"),
    )

    client: Mapped[Client | None] = relationship()
    responsible: Mapped[User | None] = relationship()
    sections: Mapped[list[ProjectSection]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="ProjectSection.sort"
    )


class ProjectSection(TenantMixin, Base):
    __tablename__ = "project_sections"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(300))
    sort: Mapped[int] = mapped_column(Integer, default=0)
    difficulty_level: Mapped[str | None] = mapped_column(String(50), nullable=True)
    conditions: Mapped[list] = mapped_column(JSONType, default=list)
    # Werkora (D-W8): uid planu z Projektowania, z którego powstała sekcja („Do Wycen”); ponowna wysyłka go zastępuje
    source_plan_uid: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True, index=True)

    project: Mapped[Project] = relationship(back_populates="sections")
    items: Mapped[list[EstimateItem]] = relationship(
        back_populates="section", cascade="all, delete-orphan", order_by="EstimateItem.sort"
    )


class EstimateItem(TenantMixin, Base, TimestampMixin):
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


class ItemComponent(TenantMixin, Base):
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


class ProjectVersion(TenantMixin, Base):
    __tablename__ = "project_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    data: Mapped[dict] = mapped_column(JSONType)  # pełny stan projektu
    totals: Mapped[dict] = mapped_column(JSONType)  # wynik silnika (podsumowanie)
    # E5-03: draft / approved; zatwierdzona = tylko do odczytu (app/immutability.py + wyzwalacz w bazie)
    status: Mapped[str] = mapped_column(String(10), default="draft", server_default="draft")
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    __table_args__ = (UniqueConstraint("project_id", "number"),
                      CheckConstraint("status IN ('draft', 'approved')", name="ck_project_versions_status"))


class Offer(TenantMixin, Base):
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
    # E5-02: archiwum – PDF wysłany klientowi i wersja z rozbiciem kosztów (tylko role z kosztami),
    # opcje wystawienia; reconstructed = oferta sprzed 0.6.0, PDF odtworzony po aktualizacji (H-4)
    document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id"), nullable=True)
    breakdown_document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id"), nullable=True)
    options: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    reconstructed: Mapped[bool] = mapped_column(Boolean, default=False)
    project: Mapped[Project] = relationship()
    document: Mapped[Document | None] = relationship(foreign_keys=[document_id])
    breakdown_document: Mapped[Document | None] = relationship(foreign_keys=[breakdown_document_id])
    __table_args__ = (UniqueConstraint("tenant_id", "number", name="uq_offers_tenant_number"),)


class Document(TenantMixin, Base):
    """Plik w magazynie dokumentów (E5-01). Wiersz i plik są niezmienne; SHA-256 sprawdzany przy każdym
    odczycie. Klucz w magazynie: <uuid firmy>/<rodzaj>/<uuid>.<rozszerzenie> – bez danych osobowych."""

    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(30))  # offer_pdf / offer_breakdown_pdf
    storage_key: Mapped[str] = mapped_column(String(300))
    sha256: Mapped[str] = mapped_column(String(64))
    size: Mapped[int] = mapped_column(Integer)
    mime: Mapped[str] = mapped_column(String(100))
    filename: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    meta: Mapped[dict] = mapped_column(JSONType, default=dict)
    __table_args__ = (UniqueConstraint("storage_key", name="uq_documents_storage_key"),
                      CheckConstraint("size >= 0", name="ck_documents_size"))


class ProjectTemplate(TenantMixin, Base, TimestampMixin):
    """Szablon projektu: sekcje + pozycje (kody zestawów i ilości). W pełni edytowalny."""

    __tablename__ = "project_templates"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    object_type: Mapped[str] = mapped_column(String(100), default="")
    area_m2: Mapped[Decimal | None] = mapped_column(QTY, nullable=True)
    description: Mapped[str] = mapped_column(Text, default="")
    data: Mapped[dict] = mapped_column(JSONType)  # {"sections":[{"name":..,"items":[{"assembly":code,"quantity":n}]}]}
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (UniqueConstraint("tenant_id", "name", name="uq_project_templates_tenant_name"),)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    # firma, której dotyczy zdarzenie; puste dla zdarzeń konta (np. logowanie przed wyborem firmy)
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("tenants.id"), nullable=True, index=True)
    ts: Mapped[datetime] = mapped_column(UTCDateTime(), default=now, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(50))
    entity: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    project_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    detail: Mapped[dict] = mapped_column(JSONType, default=dict)
    # E7-04a: zdarzenia bezpieczeństwa – adres i przeglądarka (ASVS 16.2); puste dla zdarzeń bez żądania
    ip: Mapped[str] = mapped_column(String(64), default="", server_default="")
    user_agent: Mapped[str] = mapped_column(String(200), default="", server_default="")


# ---------------- raporty z budowy (Werkora: pracownicy na telefonie) ----------------


class SiteReport(TenantMixin, Base):
    """Raport z budowy: zużyty materiał i godziny pracy na zleceniu (projekcie), wysłany przez pracownika
    z telefonu lub tabletu. Po wysłaniu niezmienny – koszty to kopia cen i stawek z chwili wysłania
    (zmiana cennika nie zmienia rozliczenia). Błędny raport szef usuwa, a pracownik wysyła nowy."""

    __tablename__ = "site_reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    report_date: Mapped[date] = mapped_column(Date)
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")
    currency: Mapped[str] = mapped_column(String(3), default="PLN")
    material_cost: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    labor_cost: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    labor_hours: Mapped[Decimal] = mapped_column(QTY, default=Decimal("0"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)
    # klucz idempotencji z klienta: ponowna wysyłka tego samego raportu nie tworzy duplikatu
    client_request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    project: Mapped[Project] = relationship()
    author: Mapped[User | None] = relationship()
    materials: Mapped[list[SiteReportMaterial]] = relationship(
        back_populates="report", cascade="all, delete-orphan", order_by="SiteReportMaterial.id")
    labor: Mapped[list[SiteReportLabor]] = relationship(
        back_populates="report", cascade="all, delete-orphan", order_by="SiteReportLabor.id")
    __table_args__ = (UniqueConstraint("tenant_id", "author_id", "client_request_id", name="uq_site_reports_request"),)


class SiteReportMaterial(TenantMixin, Base):
    __tablename__ = "site_report_materials"
    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("site_reports.id", ondelete="CASCADE"), index=True)
    material_id: Mapped[int | None] = mapped_column(ForeignKey("materials.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(300))
    unit: Mapped[str] = mapped_column(String(20), default="szt")
    quantity: Mapped[Decimal] = mapped_column(QTY)
    unit_cost: Mapped[Decimal] = mapped_column(PRICE, default=Decimal("0"))  # cena zakupu z chwili wysłania
    price_missing: Mapped[bool] = mapped_column(Boolean, default=False)
    report: Mapped[SiteReport] = relationship(back_populates="materials")
    __table_args__ = (CheckConstraint("quantity > 0", name="ck_site_report_materials_quantity"),)


class SiteReportLabor(TenantMixin, Base):
    __tablename__ = "site_report_labor"
    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("site_reports.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    worker_name: Mapped[str] = mapped_column(String(200))
    trade_name: Mapped[str] = mapped_column(String(100), default="")
    hours: Mapped[Decimal] = mapped_column(QTY)
    hourly_rate: Mapped[Decimal] = mapped_column(PRICE, default=Decimal("0"))  # stawka z chwili wysłania
    report: Mapped[SiteReport] = relationship(back_populates="labor")
    __table_args__ = (CheckConstraint("hours > 0 AND hours <= 24", name="ck_site_report_labor_hours"),)


# ---------------- Werkora: moduły firmy i role w modułach (krok 2 planu scalenia) ----------------

MODULES = ("ESTIMATE", "TIME", "PROJECTS")  # kody jak w sklepie Werkora (Wyceny, Czas pracy, Projektowanie)
# Role w modułach innych niż Wyceny (rola w Wycenach = TenantMember.role). Właściciel i administrator firmy
# mają pełny dostęp do każdego modułu, który firma ma.
MODULE_ROLES = {"TIME": ("admin", "manager", "employee", "accountant"), "PROJECTS": ("designer", "viewer")}


class TenantModule(Base, TimestampMixin, TenantMixin):
    """Moduł, do którego firma ma dostęp (licencja). Na razie włączany przez operatora
    (python -m app.platform), później ze sklepu Werkora (API licencji)."""

    __tablename__ = "tenant_modules"
    id: Mapped[int] = mapped_column(primary_key=True)
    module: Mapped[str] = mapped_column(String(20))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    valid_until: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    __table_args__ = (UniqueConstraint("tenant_id", "module", name="uq_tenant_modules_tenant_module"),
                      CheckConstraint("module IN ('ESTIMATE', 'TIME', 'PROJECTS')", name="ck_tenant_modules_module"))


class MemberModuleRole(Base, TimestampMixin, TenantMixin):
    """Rola członka firmy w module Czas pracy albo Projektowanie."""

    __tablename__ = "member_module_roles"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    module: Mapped[str] = mapped_column(String(20))
    role: Mapped[str] = mapped_column(String(20))
    __table_args__ = (UniqueConstraint("tenant_id", "user_id", "module", name="uq_member_module_roles"),
                      CheckConstraint("module IN ('TIME', 'PROJECTS')", name="ck_member_module_roles_module"))


class PlanFile(Base, TimestampMixin, TenantMixin):
    """Werkora (wspólna baza, faza 5): plik projektu Projektowania (.planer) zapisany na serwerze firmy.

    Treść pliku w magazynie dokumentów (klucz ``storage_key``), tu tylko metadane. ``uid`` = identyfikator
    projektu z Projektowania (stały między zapisami); ``revision`` rośnie przy każdym zapisie – zapis
    z nieaktualnej rewizji jest odrzucany (konflikt), żeby dwa urządzenia nie nadpisywały sobie zmian."""

    __tablename__ = "plan_files"
    id: Mapped[int] = mapped_column(primary_key=True)
    uid: Mapped[uuid.UUID] = mapped_column(Uuid)
    name: Mapped[str] = mapped_column(String(200))
    revision: Mapped[int] = mapped_column(Integer, default=1)
    size: Mapped[int] = mapped_column(Integer, default=0)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(200))
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    estimate_project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"),
                                                            nullable=True)
    __table_args__ = (UniqueConstraint("tenant_id", "uid", name="uq_plan_files_tenant_uid"),)

    updated_by: Mapped[User | None] = relationship()


# Rejestracja filtra firmy (zdarzenia sesji) – zawsze razem z modelem.
from . import tenancy  # noqa: E402,F401
from . import immutability  # noqa: E402
from . import settings_history  # noqa: E402,F401

immutability.install_ddl_events(Base.metadata)
