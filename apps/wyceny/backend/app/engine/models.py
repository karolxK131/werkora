"""Struktury wejścia i wyjścia silnika. Niezależne od bazy danych."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum


class CostComponent(str, Enum):
    """Składniki kosztów bezpośrednich (rozdzielone zgodnie z pkt 13 zlecenia)."""

    M = "M"  # koszt zakupu materiałów
    R = "R"  # koszt robocizny
    S = "S"  # koszt sprzętu
    T = "T"  # koszty transportu
    D = "D"  # koszty dodatkowe


DIRECT_COMPONENTS = ("M", "R", "S", "T", "D")


class CalcMethod(str, Enum):
    DETAILED = "detailed"  # kalkulacja szczegółowa (materiały + robocizna + sprzęt + narzuty)
    SIMPLIFIED = "simplified"  # uproszczona: pozycje z ręcznie podanym kosztem jednostkowym; ta sama matematyka
    LUMP_SUM = "lump_sum"  # ryczałt: cena netto projektu podana ręcznie, silnik liczy koszt i marżę
    UNIT_PRICE = "unit_price"  # według cen jednostkowych: każda pozycja ma stałą cenę jednostkową
    INDIVIDUAL = "individual"  # indywidualna: mieszana, pozycje mogą mieć cenę ręczną lub liczoną


class PricingMode(str, Enum):
    CALCULATED = "calculated"  # cena z kosztów + narzutów
    FIXED_UNIT_PRICE = "fixed_unit_price"  # cena jednostkowa podana ręcznie (narzuty nie są naliczane)


@dataclass(frozen=True)
class MaterialLine:
    name: str
    unit: str
    qty_per_unit: Decimal  # ilość materiału na jednostkę pozycji
    unit_cost: Decimal  # cena zakupu w walucie projektu
    waste_pct: Decimal = Decimal("0")  # współczynnik zużycia / zapas, np. 5 = +5%
    price_missing: bool = False


@dataclass(frozen=True)
class LaborLine:
    name: str
    unit: str
    qty_per_unit: Decimal  # ile jednostek czynności na jednostkę pozycji
    norm_hours: Decimal  # normatywny czas (h) na jednostkę czynności w warunkach standardowych
    rate: Decimal  # stawka godzinowa (koszt roboczogodziny) w walucie projektu
    hours_by_level: dict[str, Decimal] = field(default_factory=dict)  # opcjonalne czasy dla poziomów trudności
    trade: str = ""  # rodzaj pracy (np. elektryk, teletechnik)


@dataclass(frozen=True)
class EquipmentLine:
    name: str
    unit: str
    qty_per_unit: Decimal
    unit_cost: Decimal
    price_missing: bool = False  # np. cena sprzętu w innej walucie niż projekt (M-02)


@dataclass(frozen=True)
class OtherCostLine:
    name: str
    component: str  # "T" (transport) lub "D" (dodatkowe)
    qty_per_unit: Decimal
    unit_cost: Decimal


@dataclass
class ItemInput:
    id: str
    name: str
    unit: str
    quantity: Decimal
    materials: list[MaterialLine] = field(default_factory=list)
    labor: list[LaborLine] = field(default_factory=list)
    equipment: list[EquipmentLine] = field(default_factory=list)
    other: list[OtherCostLine] = field(default_factory=list)
    pricing_mode: PricingMode = PricingMode.CALCULATED
    fixed_unit_price: Decimal | None = None
    difficulty_level: str | None = None  # None = dziedzicz z sekcji/projektu
    conditions: tuple[str, ...] = ()
    inherit_conditions: bool = True


@dataclass
class SectionInput:
    id: str
    name: str
    items: list[ItemInput]
    difficulty_level: str | None = None
    conditions: tuple[str, ...] = ()


@dataclass(frozen=True)
class Surcharge:
    """Narzut naliczany od wybranej podstawy.

    base: kody składników (M, R, S, T, D) i/lub kody wcześniejszych narzutów.
    kind: "cost" (koszt rzeczywisty firmy, np. koszty pośrednie, rezerwa)
          lub "profit" (zysk / marża). Ujemny procent = rabat.
    """

    code: str
    name: str
    pct: Decimal
    base: tuple[str, ...]
    kind: str = "profit"
    enabled: bool = True


@dataclass(frozen=True)
class CrewSettings:
    crew_size: int = 2
    hours_per_day: Decimal = Decimal("8")
    productivity: Decimal = Decimal("1")  # wydajność zespołu; 0.85 => czas pracy /0.85
    deadline_days: Decimal | None = None


@dataclass
class EstimateInput:
    sections: list[SectionInput]
    surcharges: list[Surcharge] = field(default_factory=list)
    vat_rate: Decimal = Decimal("23")
    level_factors: dict[str, Decimal] = field(default_factory=dict)
    condition_factors: dict[str, Decimal] = field(default_factory=dict)
    default_level: str = "standard"
    project_conditions: tuple[str, ...] = ()
    crew: CrewSettings = field(default_factory=CrewSettings)
    method: CalcMethod = CalcMethod.DETAILED
    lump_sum_net: Decimal | None = None


# ---------- wyniki ----------


@dataclass
class LineResult:
    kind: str  # material / labor / equipment / other
    name: str
    unit: str
    quantity: Decimal  # ilość całkowita (dla robocizny: ilość czynności)
    unit_cost: Decimal
    cost: Decimal  # zaokrąglony koszt linii
    hours: Decimal = Decimal("0")
    hours_per_unit: Decimal = Decimal("0")
    factor: Decimal = Decimal("1")
    price_missing: bool = False
    explanation: str = ""


@dataclass
class ItemResult:
    id: str
    name: str
    unit: str
    quantity: Decimal
    lines: list[LineResult]
    costs: dict[str, Decimal]  # M, R, S, T, D (zaokrąglone)
    direct_cost: Decimal
    labor_hours: Decimal
    surcharges: dict[str, Decimal]  # udział pozycji w każdym narzucie (niezaokrąglony)
    unit_price: Decimal  # cena jednostkowa netto dla klienta
    value: Decimal  # wartość netto = cena jednostkowa * ilość
    cost_total: Decimal  # koszt rzeczywisty (bezpośredni + narzuty kosztowe)
    margin: Decimal
    pricing_mode: str
    warnings: list[str]


@dataclass
class SectionResult:
    id: str
    name: str
    items: list[ItemResult]
    costs: dict[str, Decimal]
    direct_cost: Decimal
    labor_hours: Decimal
    value: Decimal
    margin: Decimal


@dataclass
class SurchargeResult:
    code: str
    name: str
    pct: Decimal
    base: tuple[str, ...]
    kind: str
    base_amount: Decimal
    amount: Decimal


@dataclass
class EstimateResult:
    sections: list[SectionResult]
    costs: dict[str, Decimal]
    direct_cost: Decimal
    surcharges: list[SurchargeResult]
    calculated_net: Decimal  # suma wartości pozycji
    rounding_diff: Decimal  # różnica z zaokrągleń cen jednostkowych
    lump_sum_adjustment: Decimal
    net: Decimal
    vat_rate: Decimal
    vat: Decimal
    gross: Decimal
    cost_total: Decimal
    margin: Decimal
    margin_pct: Decimal  # marża / cena netto * 100
    markup_pct: Decimal  # marża / koszt * 100
    labor_hours: Decimal
    duration_days: Decimal
    workers_for_deadline: int | None
    warnings: list[str]
    # pozycje z ręczną ceną: cena sprzedaży minus ich koszt bezpośredni (niewchodzący do podstaw narzutów)
    fixed_adjustment: Decimal = Decimal("0")
