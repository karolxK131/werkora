"""Koszt pracy pracownika w miesiącu – czysta funkcja bez bazy (CURRENCY_DESIGN.md §3, przypadki C-01…C-03).

Wejście: zatwierdzone dni pracy (z podziałem na projekty) i warunki wynagrodzenia obowiązujące w dniach
miesiąca. Wyjście: wiersze kosztu w walucie warunków. Przeliczenie na PLN robi serwis (kurs wg polityki).
Kwoty: Decimal, zaokrąglenie ROUND_HALF_UP do groszy tylko na końcu (wiersz), kwoty stałe bez różnic groszowych.

ZAŁOŻENIA DO POTWIERDZENIA (szef):
- K1: pensja miesięczna – koszt godziny = stawka kosztu ustawiona przez pracodawcę (D-05), a gdy jej brak:
  pensja / wymiar godzin miesiąca przy pełnym etacie („stawka domyślna”). Różnica między pensją a sumą
  godzin × stawka to „koszt nieprzypisany” (może być ujemna, gdy stawka pracodawcy jest wyższa).
- K2: zmiana pensji w trakcie miesiąca – kwota proporcjonalnie do dni kalendarzowych obowiązywania.
- K3: stawka dzienna – za każdy dzień z godzinami pracy, w dniu dzielona proporcjonalnie do minut projektów.
- K4: czas pracy nierozdzielony na projekty liczymy po tej samej stawce jako „bez projektu”.
- K5: składnik stały – proporcjonalnie do dni obowiązywania; jednorazowy – w miesiącu daty obowiązywania.
  Oba bez przypisania do projektu.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

CALC_VERSION = "2026.1"
DEFAULT_NORM_MIN = 168 * 60


@dataclass
class CostDay:
    work_date: date
    worked_minutes: int
    allocations: list[tuple[str, int | None, int]] = field(default_factory=list)  # (kategoria, projekt, minuty)


@dataclass
class Term:
    id: int | None
    component: str           # base / fixed / additional
    pay_kind: str            # hourly / monthly / daily / lump_sum
    amount: Decimal
    currency: str
    valid_from: date
    valid_to: date | None = None
    cost_hourly_rate: Decimal | None = None
    employer_cost_factor: Decimal | None = None


@dataclass
class CostRow:
    category: str            # project / internal / other / unallocated / unassigned / fixed / additional
    project_id: int | None
    minutes: int
    currency: str
    amount: Decimal
    pay_terms_id: int | None
    pay_kind: str
    unit_rate: Decimal | None = None
    default_rate: bool = False
    employer_cost_factor: Decimal | None = None


def money(x: Decimal, minor_units: int = 2) -> Decimal:
    return x.quantize(Decimal(1).scaleb(-minor_units), rounding=ROUND_HALF_UP)


def month_days(m: date) -> list[date]:
    nxt = (m.replace(day=28) + timedelta(days=4)).replace(day=1)
    return [m + timedelta(days=i) for i in range((nxt - m).days)]


def _active(t: Term, d: date) -> bool:
    return t.valid_from <= d and (t.valid_to is None or t.valid_to >= d)


def _split(day: CostDay) -> list[tuple[str, int | None, int]]:
    """Minuty dnia według przypisania; reszta czasu pracy = „bez projektu” (K4)."""
    parts = [(c, p, m) for c, p, m in day.allocations if m > 0]
    rest = day.worked_minutes - sum(m for _, _, m in parts)
    if rest > 0:
        parts.append(("unallocated", None, rest))
    return parts


def labor_cost(month: date, days: list[CostDay], terms: list[Term], norm_minutes: int | None = None,
               minor_units: dict[str, int] | None = None) -> list[CostRow]:
    units = minor_units or {}
    dates = month_days(month)
    n_days = len(dates)
    by_date = {d.work_date: d for d in days if d.worked_minutes > 0}
    rows: list[CostRow] = []

    for t in terms:
        period = [d for d in dates if _active(t, d)]
        if not period and not (t.pay_kind == "lump_sum" and t.valid_from in dates):
            continue
        mu = units.get(t.currency, 2)
        base = dict(currency=t.currency, pay_terms_id=t.id, pay_kind=t.pay_kind,
                    employer_cost_factor=t.employer_cost_factor)

        if t.component != "base" or t.pay_kind == "lump_sum":
            # K5: składniki stałe i jednorazowe – bez przypisania do projektu
            cat = "fixed" if t.component == "fixed" else "additional"
            if t.pay_kind == "lump_sum":
                if t.valid_from in dates:
                    rows.append(CostRow(cat, None, 0, amount=money(t.amount, mu), **base))
            else:
                rows.append(CostRow(cat, None, 0, amount=money(t.amount * len(period) / n_days, mu), **base))
            continue

        minutes: dict[tuple[str, int | None], int] = defaultdict(int)
        shares: dict[tuple[str, int | None], Decimal] = defaultdict(Decimal)
        worked_days = 0
        for d in period:
            day = by_date.get(d)
            if day is None:
                continue
            worked_days += 1
            for c, p, m in _split(day):
                minutes[(c, p)] += m
                if t.pay_kind == "daily":
                    shares[(c, p)] += t.amount * m / day.worked_minutes

        if t.pay_kind == "hourly":
            for (c, p), m in minutes.items():
                rows.append(CostRow(c, p, m, amount=money(t.amount * m / 60, mu), unit_rate=t.amount, **base))
        elif t.pay_kind == "daily":
            total = money(t.amount * worked_days, mu)
            part = [CostRow(c, p, minutes[(c, p)], amount=money(v, mu), unit_rate=t.amount, **base)
                    for (c, p), v in shares.items()]
            if part:  # różnica groszowa do największego wiersza (suma = dni × stawka)
                biggest = max(part, key=lambda r: r.amount)
                biggest.amount += total - sum(r.amount for r in part)
            rows += part
        else:  # monthly
            prorated = money(t.amount * len(period) / n_days, mu)
            default = t.cost_hourly_rate is None
            hourly = t.cost_hourly_rate if not default else t.amount / Decimal(norm_minutes or DEFAULT_NORM_MIN) * 60
            part = [CostRow(c, p, m, amount=money(hourly * m / 60, mu), unit_rate=money(hourly, 4),
                            default_rate=default, **base) for (c, p), m in minutes.items()]
            rows += part
            rest = prorated - sum((r.amount for r in part), Decimal(0))
            if rest:
                rows.append(CostRow("unassigned", None, 0, amount=rest, unit_rate=money(hourly, 4),
                                    default_rate=default, **base))
    return rows
