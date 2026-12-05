"""Polskie święta ustawowe dni wolne od pracy (ustawa o dniach wolnych od pracy).

Wigilia (24 grudnia) jest dniem wolnym od 2025 r. Wynik wpływa na wymiar czasu pracy, dlatego
lista jest zapisywana w tabeli public_holidays (dane, nie stałe w kodzie) i może być poprawiona.
"""

from __future__ import annotations

from datetime import date, timedelta


def easter(year: int) -> date:
    """Niedziela Wielkanocna (algorytm Meeusa/Jonesa/Butchera, kalendarz gregoriański)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7  # noqa: E741
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return date(year, month, day)


def polish_holidays(year: int) -> list[tuple[date, str]]:
    e = easter(year)
    days = [
        (date(year, 1, 1), "Nowy Rok"),
        (date(year, 1, 6), "Święto Trzech Króli"),
        (e, "Wielkanoc"),
        (e + timedelta(days=1), "Poniedziałek Wielkanocny"),
        (date(year, 5, 1), "Święto Pracy"),
        (date(year, 5, 3), "Święto Konstytucji 3 Maja"),
        (e + timedelta(days=49), "Zielone Świątki"),
        (e + timedelta(days=60), "Boże Ciało"),
        (date(year, 8, 15), "Wniebowzięcie Najświętszej Maryi Panny"),
        (date(year, 11, 1), "Wszystkich Świętych"),
        (date(year, 11, 11), "Narodowe Święto Niepodległości"),
        (date(year, 12, 25), "Boże Narodzenie (pierwszy dzień)"),
        (date(year, 12, 26), "Boże Narodzenie (drugi dzień)"),
    ]
    if year >= 2025:
        days.append((date(year, 12, 24), "Wigilia Bożego Narodzenia"))
    return sorted(days)


def ensure_holidays(db, years: range) -> int:
    """Dopisuje brakujące święta (nie nadpisuje poprawek operatora). Zwraca liczbę dodanych."""
    from sqlalchemy.dialects.postgresql import insert

    from .models import PublicHoliday

    rows = [{"date": d, "country": "PL", "name": n} for y in years for d, n in polish_holidays(y)]
    if not rows:
        return 0
    res = db.execute(insert(PublicHoliday).values(rows).on_conflict_do_nothing())
    return res.rowcount or 0
