"""Kalkulator zapotrzebowania na przewody i elementy tras.

Silnik liczy tylko ILOŚCI. Koszty i czas montażu powstają po dodaniu wyniku
do kosztorysu jako zwykła pozycja (te same reguły co wszędzie, bez duplikacji).
Wartości domyślne metod prowadzenia są przykładowe i edytowalne w bazie.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from decimal import Decimal

from .rounding import q


@dataclass(frozen=True)
class CableInput:
    route_length: Decimal  # długość trasy głównej [m]
    runs: int = 1  # liczba przewodów prowadzonych równolegle tą trasą (np. 3 żyły jednożyłowe H07V)
    points: int = 0  # liczba punktów zasilanych z trasy
    drop_per_point: Decimal = Decimal("0")  # podejście/zejście do punktu [m]
    branches: int = 0  # liczba odgałęzień
    branch_length: Decimal = Decimal("0")  # średnia długość odgałęzienia [m]
    end_allowance: Decimal = Decimal("0")  # zapas na podłączenie na każdym końcu [m]
    reserve_pct: Decimal = Decimal("0")  # współczynnik zapasu materiałowego [%]
    method: str = "podtynkowy"
    uses_conduit: bool = False  # peszel / rurka
    uses_tray: bool = False  # koryto / drabinka / konstrukcja
    fixing_spacing: Decimal | None = None  # rozstaw uchwytów/mocowań [m]; None = brak mocowań
    conduit_reserve_pct: Decimal = Decimal("0")


@dataclass
class CableResult:
    length_per_run: Decimal
    cable_length: Decimal  # całkowita długość przewodu do zamówienia [m], zaokrąglona w górę
    conduit_length: Decimal
    tray_length: Decimal
    fixings: int
    terminations: int
    steps: list[str] = field(default_factory=list)


def _n(x) -> str:
    """Liczba do opisu kroków: przecinek dziesiętny, bez zbędnych zer i notacji naukowej ('25.50' → '25,5')."""
    d = Decimal(str(x)).normalize()
    return format(d if d != 0 else Decimal(0), "f").replace(".", ",")


def _ceil_m(x: Decimal) -> Decimal:
    return Decimal(math.ceil(x))


def calculate_cable(c: CableInput) -> CableResult:
    if q(c.route_length) < 0:
        raise ValueError("Długość trasy nie może być ujemna")
    if c.runs < 1:
        raise ValueError("Liczba przewodów musi wynosić co najmniej 1")
    steps: list[str] = []
    terminations = c.points + c.branches + 1  # zakończenia: każdy punkt, każde odgałęzienie, początek trasy
    per_run = (
        q(c.route_length)
        + c.branches * q(c.branch_length)
        + c.points * q(c.drop_per_point)
        + terminations * q(c.end_allowance)
    )
    steps.append(
        f"Na 1 przewód: trasa {_n(c.route_length)} + odgałęzienia {c.branches}×{_n(c.branch_length)} "
        f"+ podejścia {c.points}×{_n(c.drop_per_point)} + zakończenia {terminations}×{_n(c.end_allowance)} "
        f"= {_n(per_run)} m"
    )
    raw = per_run * c.runs * (1 + q(c.reserve_pct) / 100)
    cable = _ceil_m(raw)
    steps.append(f"× {c.runs} przewodów × (1 + {_n(c.reserve_pct)}% zapasu) = {_n(raw.quantize(Decimal('0.01')))} m → {_n(cable)} m")

    conduit = Decimal("0")
    if c.uses_conduit:
        conduit_raw = (
            q(c.route_length) + c.branches * q(c.branch_length) + c.points * q(c.drop_per_point)
        ) * (1 + q(c.conduit_reserve_pct) / 100)
        conduit = _ceil_m(conduit_raw)
        steps.append(f"Peszel/rurka: długość trasy z odgałęzieniami i podejściami → {_n(conduit)} m")

    tray = Decimal("0")
    if c.uses_tray:
        tray = _ceil_m(q(c.route_length) * (1 + q(c.conduit_reserve_pct) / 100))
        steps.append(f"Koryto/drabinka: {_n(tray)} m")

    fixings = 0
    if c.fixing_spacing and q(c.fixing_spacing) > 0:
        fixed_len = q(c.route_length) + c.branches * q(c.branch_length)
        fixings = math.ceil(fixed_len / q(c.fixing_spacing)) + 1 + c.branches
        steps.append(f"Mocowania co {_n(c.fixing_spacing)} m na {_n(fixed_len)} m → {fixings} szt.")

    return CableResult(
        length_per_run=per_run,
        cable_length=cable,
        conduit_length=conduit,
        tray_length=tray,
        fixings=fixings,
        terminations=terminations,
        steps=steps,
    )
