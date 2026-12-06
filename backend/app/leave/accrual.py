"""Wymiar urlopu wypoczynkowego – czyste funkcje (TIME_TRACKING_DESIGN.md §7.2, KP art. 152–155²).

Wynik zawiera opis obliczenia (`calculation`) widoczny dla kadr. Saldo trzymane w minutach: jeden dzień
urlopu w wymiarze = 8 h (art. 154² §2); wykorzystanie dnia = norma dobowa pracownika (8 h × etat).

ZAŁOŻENIA DO POTWIERDZENIA (szef, kierownik, administrator – D-10), opisane też w PR:
- U1: staż = okresy wpisane przez kadry (poprzednie zatrudnienia, nauka, okresy z zaświadczeń ZUS od 2026)
  + czas współpracy w firmie do końca roku. 10 lat stażu w trakcie roku → 26 dni za cały rok.
- U2: zatrudnienie od / do w trakcie roku → proporcjonalnie: 1/12 wymiaru za każdy miesiąc kalendarzowy,
  w którym trwała współpraca (niepełny miesiąc w górę). Nie obsługujemy osobno „pierwszej pracy w życiu”
  (1/12 z dołu po każdym miesiącu – art. 153 §1): kadry korygują wtedy wymiar ręcznie z powodem.
- U3: etat – wymiar × etat, niepełny dzień w górę; przy zmianie etatu w roku liczymy według etatu
  obowiązującego na koniec współpracy w danym roku (zmiany w trakcie roku – korekta ręczna z powodem).
- U4: niewykorzystany urlop z poprzedniego roku przechodzi w całości (urlop zaległy, do 30 września).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

DAY_MIN = 480  # 1 dzień urlopu w wymiarze = 8 h


def months_between(a: date, b: date) -> int:
    """Pełne miesiące stażu od a do b (włącznie z dniem b)."""
    if b < a:
        return 0
    e = b + timedelta(days=1)  # koniec okresu (wyłącznie)
    m = (e.year - a.year) * 12 + (e.month - a.month)
    if e.day < a.day:  # niepełny ostatni miesiąc
        m -= 1
    return max(0, m)


def calendar_months_in_year(start: date, end: date | None, year: int) -> int:
    """Miesiące kalendarzowe roku, w których trwała współpraca (niepełny miesiąc liczony jako pełny)."""
    s = max(start, date(year, 1, 1))
    e = min(end or date(year, 12, 31), date(year, 12, 31))
    if e < s:
        return 0
    return (e.month - s.month) + 1


@dataclass(frozen=True)
class AccrualInput:
    year: int
    cooperation_start: date
    cooperation_end: date | None
    fte: Decimal
    prior_seniority_months: int = 0
    education_seniority_months: int = 0


def annual_leave(inp: AccrualInput) -> tuple[int, dict]:
    """Wymiar urlopu wypoczynkowego w minutach i opis obliczenia."""
    year_end = date(inp.year, 12, 31)
    last_day = min(inp.cooperation_end or year_end, year_end)
    in_company = months_between(inp.cooperation_start, last_day)
    seniority = inp.prior_seniority_months + inp.education_seniority_months + in_company
    base = 26 if seniority >= 120 else 20
    fte = Decimal(inp.fte)
    by_fte = math.ceil(base * fte - Decimal("0.0001")) if fte < 1 else base
    months = calendar_months_in_year(inp.cooperation_start, inp.cooperation_end, inp.year)
    days = by_fte if months >= 12 else math.ceil(Decimal(by_fte) * months / 12 - Decimal("0.0001"))
    calc = {
        "rok": inp.year,
        "staz_miesiace": seniority,
        "staz_skladniki": {"wczesniejsze": inp.prior_seniority_months, "nauka": inp.education_seniority_months,
                           "w_firmie": in_company},
        "wymiar_bazowy_dni": base,
        "etat": str(fte.normalize()),
        "po_etacie_dni": by_fte,
        "miesiace_w_roku": months,
        "dni": days,
        "godziny": days * DAY_MIN // 60,
        "zasady": "art. 154 (20/26 dni), 154 §2 (etat, w górę), 155¹ (proporcja 1/12, w górę)",
    }
    return days * DAY_MIN, calc


def contractual_leave(days: int, year: int, start: date, end: date | None) -> tuple[int, dict]:
    """Dni wolne wg umowy zlecenia – limit z umowy, proporcjonalnie do miesięcy współpracy w roku."""
    months = calendar_months_in_year(start, end, year)
    d = days if months >= 12 else math.ceil(Decimal(days) * months / 12 - Decimal("0.0001"))
    return d * DAY_MIN, {"rok": year, "dni_z_umowy": days, "miesiace_w_roku": months, "dni": d,
                         "zasady": "limit z umowy, proporcjonalnie do miesięcy współpracy"}


def day_usage_minutes(daily_norm_min: int, fte: Decimal) -> int:
    """Ile minut salda zużywa jeden dzień urlopu (T-12: etat 1/2 → 240 min)."""
    return int((Decimal(daily_norm_min) * Decimal(fte)).to_integral_value())
