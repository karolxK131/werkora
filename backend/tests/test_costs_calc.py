"""Koszt pracy – przypadki referencyjne C-01…C-03 i założenia K1–K5 (czyste funkcje, bez bazy)."""

from datetime import date
from decimal import Decimal as D

from app.costs.calc import CostDay, Term, labor_cost

NOV = date(2026, 11, 1)


def days(n, minutes=480, start=2, alloc=None):
    out = []
    d = start
    while len(out) < n:
        wd = date(2026, 11, d)
        if wd.isoweekday() <= 5 and wd != date(2026, 11, 11):
            out.append(CostDay(wd, minutes, list(alloc or [])))
        d += 1
    return out


def total(rows):
    return sum(r.amount for r in rows)


def test_c01_hourly_eur():
    rows = labor_cost(NOV, days(12, 500), [Term(1, "base", "hourly", D("22"), "EUR", date(2026, 1, 1))])
    assert total(rows) == D("2200.00")
    assert rows[0].category == "unallocated" and rows[0].minutes == 6000


def test_c02_monthly_default_rate():
    alloc_days = [CostDay(date(2026, 11, 2), 6000, [("project", 1, 6000)]),
                  CostDay(date(2026, 11, 3), 3600, [("project", 2, 3600)])]
    rows = labor_cost(NOV, alloc_days, [Term(1, "base", "monthly", D("8000"), "PLN", date(2026, 1, 1))],
                      norm_minutes=168 * 60)
    by = {(r.category, r.project_id): r.amount for r in rows}
    assert by[("project", 1)] == D("4761.90")
    assert by[("project", 2)] == D("2857.14")
    assert by[("unassigned", None)] == D("380.96")
    assert total(rows) == D("8000.00")
    assert all(r.default_rate for r in rows)


def test_c02b_employer_rate():
    alloc_days = [CostDay(date(2026, 11, 2), 6000, [("project", 1, 6000)]),
                  CostDay(date(2026, 11, 3), 3600, [("project", 2, 3600)])]
    t = Term(1, "base", "monthly", D("8000"), "PLN", date(2026, 1, 1), cost_hourly_rate=D("55"))
    rows = labor_cost(NOV, alloc_days, [t], norm_minutes=168 * 60)
    by = {(r.category, r.project_id): r.amount for r in rows}
    assert by[("project", 1)] == D("5500.00") and by[("project", 2)] == D("3300.00")
    assert by[("unassigned", None)] == D("-800.00")
    assert not any(r.default_rate for r in rows)


def test_c03_rate_change_mid_month():
    terms = [Term(1, "base", "hourly", D("100"), "PLN", date(2026, 1, 1), date(2026, 11, 14)),
             Term(2, "base", "hourly", D("110"), "PLN", date(2026, 11, 15))]
    rows = labor_cost(NOV, days(20), terms)  # 2.11–30.11 bez 11.11: 9 dni do 14.11, 11 dni od 15.11
    by = {r.pay_terms_id: r for r in rows}
    assert by[1].minutes == 9 * 480 and by[1].amount == D("7200.00")
    assert by[2].minutes == 11 * 480 and by[2].amount == D("9680.00")


def test_monthly_salary_prorated_on_change():
    terms = [Term(1, "base", "monthly", D("6000"), "PLN", date(2026, 1, 1), date(2026, 11, 15)),
             Term(2, "base", "monthly", D("9000"), "PLN", date(2026, 11, 16))]
    rows = labor_cost(NOV, [], terms)
    assert total(rows) == D("3000.00") + D("4500.00")


def test_daily_rate_split_by_projects():
    d = [CostDay(date(2026, 11, 2), 480, [("project", 1, 160), ("project", 2, 160), ("internal", None, 160)])]
    rows = labor_cost(NOV, d, [Term(1, "base", "daily", D("100"), "CZK", date(2026, 1, 1))])
    assert total(rows) == D("100.00")
    assert sorted(r.amount for r in rows) == [D("33.33"), D("33.33"), D("33.34")]


def test_unallocated_time_and_projects():
    d = [CostDay(date(2026, 11, 2), 480, [("project", 1, 300)])]
    rows = labor_cost(NOV, d, [Term(1, "base", "hourly", D("60"), "PLN", date(2026, 1, 1))])
    by = {(r.category, r.project_id): r for r in rows}
    assert by[("project", 1)].amount == D("300.00") and by[("unallocated", None)].amount == D("180.00")


def test_fixed_and_one_time_components():
    terms = [Term(1, "base", "hourly", D("50"), "PLN", date(2026, 1, 1)),
             Term(2, "fixed", "monthly", D("500"), "PLN", date(2026, 11, 16)),
             Term(3, "additional", "lump_sum", D("1000"), "PLN", date(2026, 11, 20)),
             Term(4, "additional", "lump_sum", D("777"), "PLN", date(2026, 10, 20))]
    rows = labor_cost(NOV, days(1), terms)
    by = {r.category: r.amount for r in rows}
    assert by["fixed"] == D("250.00") and by["additional"] == D("1000.00")
    assert total(rows) == D("400.00") + D("250.00") + D("1000.00")


def test_no_terms_no_rows():
    assert labor_cost(NOV, days(3), []) == []
