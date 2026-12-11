"""Przypadki referencyjne wymiaru urlopu (KP art. 154–155¹) – do potwierdzenia przez kadry."""

from datetime import date
from decimal import Decimal

import pytest

from app.leave.accrual import AccrualInput, annual_leave, contractual_leave, day_usage_minutes, months_between


def days(**kw):
    inp = AccrualInput(**{"year": 2027, "cooperation_start": date(2020, 1, 1), "cooperation_end": None,
                          "fte": Decimal("1"), **kw})
    minutes, calc = annual_leave(inp)
    return minutes // 480, calc


@pytest.mark.parametrize("kw,expected", [
    ({}, 20),                                                           # 8 lat w firmie do końca 2027
    ({"prior_seniority_months": 23}, 20),                               # 119 miesięcy
    ({"prior_seniority_months": 24}, 26),                               # 10 lat osiągnięte 31.12.2027
    ({"cooperation_start": date(2025, 1, 1), "prior_seniority_months": 0}, 20),
    ({"education_seniority_months": 96, "cooperation_start": date(2025, 6, 1)}, 26),  # studia 8 lat + 2,5
    ({"fte": Decimal("0.5")}, 10),
    ({"fte": Decimal("0.75")}, 15),
    ({"fte": Decimal("0.3")}, 6),                                       # 6 dni (20 × 0,3)
    ({"fte": Decimal("0.33")}, 7),                                      # 6,6 → 7 (w górę)
    ({"cooperation_start": date(2027, 3, 15)}, 17),                     # 10 mies. × 20 / 12 = 16,67 → 17
    ({"cooperation_end": date(2027, 6, 30)}, 10),                       # 6 mies.
    ({"cooperation_start": date(2027, 3, 15), "fte": Decimal("0.5")}, 9),  # 10 → 8,33 → 9
])
def test_annual_leave(kw, expected):
    assert days(**kw)[0] == expected


def test_calculation_is_explained():
    _, calc = days(fte=Decimal("0.5"))
    assert calc["wymiar_bazowy_dni"] == 20 and calc["po_etacie_dni"] == 10 and calc["etat"] == "0.5"


def test_months_between():
    assert months_between(date(2020, 1, 1), date(2029, 12, 31)) == 120
    assert months_between(date(2020, 1, 15), date(2020, 2, 14)) == 1
    assert months_between(date(2020, 1, 15), date(2020, 2, 12)) == 0


def test_t12_half_time_day_uses_four_hours():
    assert day_usage_minutes(480, Decimal("0.5")) == 240


def test_contractual_leave_proportional():
    assert contractual_leave(12, 2027, date(2027, 7, 1), None)[0] == 6 * 480
