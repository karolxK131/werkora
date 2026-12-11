"""Kalkulator zajętości rozdzielnicy (moduły, rzędy, liczba obudów).

UWAGA: to kalkulacja ilościowo-kosztowa, nie dobór zabezpieczeń ani projekt
elektryczny. Dobór aparatury wymaga weryfikacji wg norm i projektu.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from decimal import Decimal

from .rounding import q


@dataclass(frozen=True)
class SwitchboardDevice:
    name: str
    quantity: int
    modules: Decimal  # szerokość w modułach (1 moduł = 17,5/18 mm)


@dataclass(frozen=True)
class SwitchboardInput:
    devices: list[SwitchboardDevice]
    rows: int  # liczba rzędów obudowy
    modules_per_row: int
    reserve_pct: Decimal = Decimal("20")  # rezerwa miejsca (przykładowa, edytowalna)


@dataclass
class SwitchboardResult:
    devices_count: int
    modules_used: Decimal
    modules_required: Decimal  # z rezerwą
    capacity_per_enclosure: int
    enclosures: int
    rows_used: int
    occupancy_pct: Decimal
    warnings: list[str] = field(default_factory=list)


def calculate_switchboard(s: SwitchboardInput) -> SwitchboardResult:
    if s.rows < 1 or s.modules_per_row < 1:
        raise ValueError("Obudowa musi mieć co najmniej 1 rząd i 1 moduł")
    used = sum((q(d.modules) * d.quantity for d in s.devices), Decimal("0"))
    count = sum(d.quantity for d in s.devices)
    required = used * (1 + q(s.reserve_pct) / 100)
    capacity = s.rows * s.modules_per_row
    enclosures = max(1, math.ceil(required / capacity)) if required > 0 else 1
    rows_used = math.ceil(used / s.modules_per_row) if used else 0
    occupancy = (used / (capacity * enclosures) * 100).quantize(Decimal("0.1"))
    warnings = []
    for d in s.devices:
        if q(d.modules) > s.modules_per_row:
            warnings.append(f"Aparat '{d.name}' ({d.modules} mod.) nie mieści się w jednym rzędzie")
    if enclosures > 1:
        warnings.append(f"Potrzeba {enclosures} obudów lub większej obudowy")
    return SwitchboardResult(
        devices_count=count,
        modules_used=used,
        modules_required=required.quantize(Decimal("0.1")),
        capacity_per_enclosure=capacity,
        enclosures=enclosures,
        rows_used=rows_used,
        occupancy_pct=occupancy,
        warnings=warnings,
    )
