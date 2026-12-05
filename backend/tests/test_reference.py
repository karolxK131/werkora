"""Kosztorysy referencyjne policzone ręcznie (D-14, E1-10b). Raport: python -m tests.reference.case"""

import pytest

from tests.reference.case import compare, load_cases, validate

CASES = load_cases()


def test_format_example_present():
    assert any(c["status"] == "synthetic" for c in CASES)


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_reference_case(case):
    validate(case)
    bad = [r for r in compare(case) if not r["ok"]]
    assert not bad, "\n".join(f"{case['id']} {r['value']}: ręcznie {r['expected']}, aplikacja {r['app']}, "
                              f"różnica {r['diff']}" for r in bad)


def test_real_cases_count_reported():
    real = [c for c in CASES if c["status"] == "real"]
    if not real:
        pytest.skip("Brak kosztorysów od Karola (D-14) – E1-10b czeka na dane")


def test_xlsx_template_roundtrip(tmp_path):
    from tests.reference.xlsx_template import convert, make
    f = tmp_path / "przyklad.xlsx"
    make(f, example=True)
    case = convert(f, status="synthetic")
    assert case["id"] == "S01" and all(r["ok"] for r in compare(case))
    empty = tmp_path / "pusty.xlsx"
    make(empty)
    with pytest.raises(ValueError):
        convert(empty)  # pusty szablon nie przejdzie walidacji (brak danych i wyniku ręcznego)
