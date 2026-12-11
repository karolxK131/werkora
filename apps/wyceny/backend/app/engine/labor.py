"""Obliczanie czasu pracy z uwzględnieniem poziomu trudności i warunków."""

from __future__ import annotations

from decimal import Decimal

from .models import LaborLine
from .rounding import q


def effective_hours_per_unit(
    line: LaborLine,
    level: str,
    level_factors: dict[str, Decimal],
    conditions: tuple[str, ...],
    condition_factors: dict[str, Decimal],
    productivity: Decimal = Decimal("1"),
) -> tuple[Decimal, Decimal, str]:
    """Zwraca (czas na jednostkę czynności, łączny współczynnik, opis).

    Kolejność:
    1. Jeśli czynność ma własny czas dla danego poziomu trudności, używamy go
       (np. gniazdo: standard 20 min, trudne 30 min). W przeciwnym razie
       czas normatywny * współczynnik poziomu.
    2. Mnożymy przez współczynniki warunków (wysokość, beton, obiekt czynny...).
       Każdy warunek liczony raz, nawet jeśli wystąpi na kilku poziomach.
    3. Dzielimy przez wydajność zespołu.
    """
    parts: list[str] = []
    if level in line.hours_by_level and line.hours_by_level[level] is not None:
        base = q(line.hours_by_level[level])
        level_factor = Decimal("1")
        parts.append(f"czas dla poziomu '{level}': {base} h")
    else:
        base = q(line.norm_hours)
        level_factor = q(level_factors.get(level, Decimal("1")))
        parts.append(f"norma {base} h × poziom '{level}' {level_factor}")

    cond_factor = Decimal("1")
    for code in sorted(set(conditions)):
        f = q(condition_factors.get(code, Decimal("1")))
        cond_factor *= f
        parts.append(f"× {code} {f}")

    prod = q(productivity) if productivity else Decimal("1")
    if prod <= 0:
        raise ValueError("Wydajność zespołu musi być większa od zera")
    if prod != 1:
        parts.append(f"÷ wydajność {prod}")

    factor = level_factor * cond_factor / prod
    return base * level_factor * cond_factor / prod, factor, " ".join(parts)
