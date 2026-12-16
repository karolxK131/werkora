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


def _pack_rows(devices: list[SwitchboardDevice], per_row: Decimal, row_width: Decimal) -> list[Decimal]:
    """Pakowanie aparatów do rzędów (aparat nie przechodzi między rzędami): najszersze najpierw, każdy w pierwszy
    rząd, w którym się mieści. ``per_row`` – użyteczna szerokość rzędu (po odjęciu rezerwy), ``row_width`` –
    pełna szerokość (aparat szerszy od użytecznej, ale mieszczący się w pustym rzędzie, dostaje własny rząd).
    Zwraca zajętość kolejnych rzędów."""
    rows: list[Decimal] = []
    for d in sorted((x for x in devices if x.quantity > 0), key=lambda x: q(x.modules), reverse=True):
        w = q(d.modules)
        if w <= 0 or w > row_width:
            continue  # nie mieści się w żadnym rzędzie – ostrzeżenie osobno
        left = d.quantity
        for i, used in enumerate(rows):  # uzupełnij istniejące rzędy
            if left <= 0:
                break
            k = min(left, int((per_row - used) // w))
            if k > 0:
                rows[i] = used + w * k
                left -= k
        fit = max(1, int(per_row // w))  # sztuk w nowym rzędzie
        while left > 0:
            k = min(left, fit)
            rows.append(w * k)
            left -= k
    return rows


def calculate_switchboard(s: SwitchboardInput) -> SwitchboardResult:
    if s.rows < 1 or s.modules_per_row < 1:
        raise ValueError("Obudowa musi mieć co najmniej 1 rząd i 1 moduł")
    used = sum((q(d.modules) * d.quantity for d in s.devices), Decimal("0"))
    count = sum(d.quantity for d in s.devices)
    required = used * (1 + q(s.reserve_pct) / 100)
    capacity = s.rows * s.modules_per_row
    row_width = Decimal(s.modules_per_row)
    per_row = row_width / (1 + q(s.reserve_pct) / 100)  # rezerwa miejsca w każdym rzędzie
    packed = _pack_rows(s.devices, per_row, row_width)
    rows_used = len(packed)
    enclosures = max(1, math.ceil(rows_used / s.rows)) if rows_used else 1
    placed = sum(packed, Decimal("0"))
    occupancy = (placed / (capacity * enclosures) * 100).quantize(Decimal("0.1"))
    warnings = []
    for d in s.devices:
        if q(d.modules) > s.modules_per_row:
            warnings.append(f"Aparat '{d.name}' ({q(d.modules).normalize():f} mod.) jest szerszy niż rząd "
                            f"({s.modules_per_row} mod.) – nie zmieści się w tej obudowie; wybierz szerszy rząd")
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
