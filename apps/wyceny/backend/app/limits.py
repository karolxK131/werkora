"""Wspólne zakresy wartości liczbowych (E1-12, M-04, H-07).

Granice wynikają z typów kolumn (NUMERIC w PostgreSQL), żeby wartość przyjęta przez API
zawsze dała się zapisać po migracji na PostgreSQL (zamiast błędu 500 albo cichego
zaokrąglenia na SQLite) oraz z sensu biznesowego (np. współczynnik trudności 0–10).
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, Field

QTY_MAX = Decimal("9999999999")  # QTY = NUMERIC(14,4): 10 cyfr przed przecinkiem
PRICE_MAX = Decimal("9999999999")  # PRICE = NUMERIC(14,4)
MONEY_MAX = Decimal("999999999999")  # MONEY = NUMERIC(14,2)
HOURS_MAX = Decimal("100000")  # norma godzin na jednostkę
PCT_MAX = Decimal("1000")  # procenty (narzuty, odpad, rezerwy); PCT = NUMERIC(8,4)
FACTOR_MAX = Decimal("10")  # współczynniki poziomu trudności i warunków
AREA_MAX = Decimal("10000000")  # m²
DAYS_MAX = Decimal("10000")
SCALE_MAX = Decimal("1000")

Qty = Annotated[Decimal, Field(ge=0, le=QTY_MAX)]
Price = Annotated[Decimal, Field(ge=0, le=PRICE_MAX)]
Money = Annotated[Decimal, Field(ge=0, le=MONEY_MAX)]
Hours = Annotated[Decimal, Field(ge=0, le=HOURS_MAX)]
Pct = Annotated[Decimal, Field(ge=0, le=PCT_MAX)]
# Narzut może być ujemny (rabat), ale nie poniżej −100%.
SurchargePct = Annotated[Decimal, Field(ge=-100, le=PCT_MAX)]
Factor = Annotated[Decimal, Field(gt=0, le=FACTOR_MAX)]
Area = Annotated[Decimal, Field(ge=0, le=AREA_MAX)]


_EMAIL_RE = re.compile(r"^[^@\s<>\"',;()\[\]\\]+@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+$")


def check_email(v: str) -> str:
    """Format adresu e-mail (1.5): jedno „@”, domena z kropką, bez spacji i znaków HTML. Pusty tekst przechodzi."""
    v = v.strip()
    if v and (len(v) > 254 or not _EMAIL_RE.match(v)):
        raise ValueError("Podaj poprawny adres e-mail")
    return v


OptEmail = Annotated[str, AfterValidator(check_email), Field(max_length=254)]  # opcjonalny (pusty dozwolony)
