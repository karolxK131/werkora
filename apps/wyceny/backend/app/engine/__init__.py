"""Silnik kalkulacyjny wycen.

Czysta logika biznesowa: brak importów bazy danych, HTTP ani UI.
Wszystkie kwoty liczone na Decimal. Każdy moduł aplikacji (API, PDF, Excel,
dashboard) korzysta wyłącznie z funkcji z tego pakietu.
"""

from .models import (
    CostComponent,
    EquipmentLine,
    EstimateInput,
    EstimateResult,
    ItemInput,
    ItemResult,
    LaborLine,
    MaterialLine,
    OtherCostLine,
    SectionInput,
    SectionResult,
    Surcharge,
    SurchargeResult,
    CrewSettings,
    CalcMethod,
    PricingMode,
)
from .calc import calculate_estimate
from .labor import effective_hours_per_unit
from .rounding import money, hours, q
from .cable import CableInput, CableResult, calculate_cable
from .switchboard import SwitchboardDevice, SwitchboardInput, SwitchboardResult, calculate_switchboard

__all__ = [
    "CostComponent",
    "EquipmentLine",
    "EstimateInput",
    "EstimateResult",
    "ItemInput",
    "ItemResult",
    "LaborLine",
    "MaterialLine",
    "OtherCostLine",
    "SectionInput",
    "SectionResult",
    "Surcharge",
    "SurchargeResult",
    "CrewSettings",
    "CalcMethod",
    "PricingMode",
    "calculate_estimate",
    "effective_hours_per_unit",
    "money",
    "hours",
    "q",
    "CableInput",
    "CableResult",
    "calculate_cable",
    "SwitchboardDevice",
    "SwitchboardInput",
    "SwitchboardResult",
    "calculate_switchboard",
]
