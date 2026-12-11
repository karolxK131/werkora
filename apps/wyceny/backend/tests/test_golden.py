"""Testy złote silnika (E1-10, ADR-011).

Wynik każdego przypadku musi być identyczny z wynikiem zapisanym na wersji odniesienia
(MVP 0.1.0). Różnica oznacza zmianę algorytmu kalkulacji, która wymaga testu
porównawczego i akceptacji przed nadpisaniem przypadków (zasada 4).
"""

import json
from pathlib import Path

import pytest

from app.services.estimate import calculate_data

CASES = sorted((Path(__file__).parent / "golden" / "cases").glob("*.json"))


def test_cases_present():
    assert len(CASES) >= 8


@pytest.mark.parametrize("path", CASES, ids=[p.stem for p in CASES])
def test_golden(path):
    case = json.loads(path.read_text(encoding="utf-8"))
    _, got = calculate_data(case["input"])
    got = json.loads(json.dumps(got, ensure_ascii=False, default=str))
    assert got == case["expected"]
