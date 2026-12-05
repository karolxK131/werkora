"""Testy silnika kalkulacyjnego. Wartości oczekiwane policzone ręcznie (opis w komentarzach)."""

from decimal import Decimal as D

import pytest

from app.engine import (
    CableInput,
    CalcMethod,
    CrewSettings,
    EquipmentLine,
    EstimateInput,
    ItemInput,
    LaborLine,
    MaterialLine,
    OtherCostLine,
    PricingMode,
    SectionInput,
    Surcharge,
    SwitchboardDevice,
    SwitchboardInput,
    calculate_cable,
    calculate_estimate,
    calculate_switchboard,
)

CONTRACTOR_SURCHARGES = [
    Surcharge("NM", "Narzut na materiały", D("20"), ("M",)),
    Surcharge("NR", "Narzut na robociznę", D("35"), ("R",)),
    Surcharge("NS", "Narzut na sprzęt", D("10"), ("S",)),
]


def socket_item(qty="10", **kw):
    return ItemInput(
        id="i1",
        name="Gniazdo 230V podtynkowe",
        unit="szt",
        quantity=D(qty),
        materials=[
            MaterialLine("Gniazdo", "szt", D("1"), D("10.00")),
            MaterialLine("Ramka", "szt", D("1"), D("5.00")),
            MaterialLine("Puszka", "szt", D("1"), D("2.00")),
            MaterialLine("Przewód YDYp 3x2,5", "m", D("6"), D("2.50"), waste_pct=D("10")),
        ],
        labor=[LaborLine("Montaż gniazda", "szt", D("1"), D("0.5"), D("80"))],
        **kw,
    )


def est(items, surcharges=None, **kw):
    return EstimateInput(
        sections=[SectionInput("s1", "Gniazda", items)],
        surcharges=CONTRACTOR_SURCHARGES if surcharges is None else surcharges,
        **kw,
    )


def test_materials_labor_surcharges_vat():
    # M = 10×(10+5+2) + 10×6×1,1×2,50 = 170 + 165 = 335,00
    # R = 10 × 0,5 h × 80 = 400,00 ; 5 h
    # NM = 67,00 ; NR = 140,00 ; netto = 942,00 ; cena jedn. 94,20
    # VAT 23% = 216,66 ; brutto 1158,66 ; marża = 942 − 735 = 207
    r = calculate_estimate(est([socket_item()]))
    assert r.costs["M"] == D("335.00")
    assert r.costs["R"] == D("400.00")
    assert r.labor_hours == D("5.0000")
    assert [s.amount for s in r.surcharges] == [D("67.00"), D("140.00"), D("0.00")]
    item = r.sections[0].items[0]
    assert item.unit_price == D("94.20")
    assert item.value == D("942.00")
    assert r.net == D("942.00")
    assert r.vat == D("216.66")
    assert r.gross == D("1158.66")
    assert r.margin == D("207.00")
    assert r.rounding_diff == D("0.00")
    assert r.margin_pct == D("21.97")  # 207/942


def test_waste_factor_quantity():
    r = calculate_estimate(est([socket_item()]))
    cable = [l for l in r.sections[0].items[0].lines if l.name.startswith("Przewód")][0]
    assert cable.quantity == D("66.0")  # 10 × 6 × 1,1


def test_labor_difficulty_levels_and_conditions():
    line = LaborLine("Montaż gniazda", "szt", D("1"), D(20) / D(60), D("60"),
                     hours_by_level={"difficult": D("0.5"), "very_difficult": D("0.75")})
    item = ItemInput("i", "Gniazdo", "szt", D("4"), labor=[line], difficulty_level="difficult",
                     conditions=("height", "concrete"))
    e = est([item], surcharges=[], condition_factors={"height": D("1.2"), "concrete": D("1.3")},
            level_factors={"standard": D("1"), "difficult": D("1.5")})
    r = calculate_estimate(e)
    # 4 × 0,5 h × 1,2 × 1,3 = 3,12 h ; × 60 = 187,20
    assert r.labor_hours == D("3.1200")
    assert r.costs["R"] == D("187.20")


def test_level_factor_used_when_no_specific_time():
    line = LaborLine("Montaż", "szt", D("1"), D("1"), D("100"))
    item = ItemInput("i", "X", "szt", D("2"), labor=[line])
    e = est([item], surcharges=[], level_factors={"standard": D("1"), "very_difficult": D("2.25")},
            default_level="very_difficult")
    r = calculate_estimate(e)
    assert r.labor_hours == D("4.5000")
    assert r.costs["R"] == D("450.00")


def test_condition_counted_once_across_levels():
    line = LaborLine("Montaż", "szt", D("1"), D("1"), D("100"))
    item = ItemInput("i", "X", "szt", D("1"), labor=[line], conditions=("height",))
    e = EstimateInput(
        sections=[SectionInput("s", "S", [item], conditions=("height",))],
        project_conditions=("height",),
        condition_factors={"height": D("1.5")},
    )
    assert calculate_estimate(e).labor_hours == D("1.5000")


def test_productivity_increases_hours():
    line = LaborLine("Montaż", "szt", D("1"), D("1"), D("100"))
    item = ItemInput("i", "X", "szt", D("8"), labor=[line])
    e = est([item], surcharges=[], crew=CrewSettings(productivity=D("0.8")))
    assert calculate_estimate(e).labor_hours == D("10.0000")


def test_polish_method_kp_z_kz_no_double_counting():
    # R = 1000, M = 500, S = 100
    # Kz 5% od M = 25 (koszt) ; Kp 70% od R+S = 770 (koszt) ; Z 10% od R+S+Kp = 187 (zysk)
    item = ItemInput("i", "X", "kpl", D("1"),
                     materials=[MaterialLine("m", "kpl", D("1"), D("500"))],
                     labor=[LaborLine("r", "h", D("10"), D("1"), D("100"))],
                     equipment=[EquipmentLine("s", "mg", D("1"), D("100"))])
    surch = [
        Surcharge("KZ", "Koszty zakupu", D("5"), ("M",), kind="cost"),
        Surcharge("KP", "Koszty pośrednie", D("70"), ("R", "S"), kind="cost"),
        Surcharge("Z", "Zysk", D("10"), ("R", "S", "KP"), kind="profit"),
    ]
    r = calculate_estimate(est([item], surcharges=surch))
    amounts = {s.code: s.amount for s in r.surcharges}
    assert amounts == {"KZ": D("25.00"), "KP": D("770.00"), "Z": D("187.00")}
    assert r.net == D("2582.00")  # 1600 + 25 + 770 + 187
    assert r.cost_total == D("2395.00")  # 1600 + 25 + 770
    assert r.margin == D("187.00")


def test_surcharge_validation():
    with pytest.raises(ValueError, match="wcześniejszym"):
        calculate_estimate(est([socket_item()], surcharges=[Surcharge("Z", "Zysk", D("10"), ("KP",))]))
    with pytest.raises(ValueError, match="powtórzenia"):
        calculate_estimate(est([socket_item()], surcharges=[Surcharge("A", "A", D("10"), ("M", "M"))]))
    with pytest.raises(ValueError, match="zarezerwowany"):
        calculate_estimate(est([socket_item()], surcharges=[Surcharge("M", "A", D("10"), ("R",))]))


def test_discount_as_negative_surcharge():
    s = CONTRACTOR_SURCHARGES + [Surcharge("RAB", "Rabat", D("-5"), ("M", "R", "S", "NM", "NR", "NS"))]
    r = calculate_estimate(est([socket_item()], surcharges=s))
    assert r.surcharges[-1].amount == D("-47.10")
    assert r.net == D("894.90")


def test_unit_price_rounding_is_explicit():
    item = ItemInput("i", "X", "szt", D("3"), other=[OtherCostLine("d", "D", D("1"), D("3.333333"))])
    r = calculate_estimate(est([item], surcharges=[]))
    # koszt = 10,00 ; cena jedn. 3,33 ; wartość 9,99 ; różnica −0,01
    assert r.costs["D"] == D("10.00")
    assert r.sections[0].items[0].unit_price == D("3.33")
    assert r.net == D("9.99")
    assert r.rounding_diff == D("-0.01")


def test_vat_rounding_half_up():
    item = ItemInput("i", "X", "szt", D("1"), other=[OtherCostLine("d", "D", D("1"), D("0.50"))])
    r = calculate_estimate(est([item], surcharges=[], vat_rate=D("23")))
    assert r.vat == D("0.12")  # 0,115 → 0,12
    r8 = calculate_estimate(est([item], surcharges=[], vat_rate=D("8")))
    assert r8.vat == D("0.04")


def test_fixed_unit_price_items_are_not_surcharged():
    calc = socket_item()
    fixed = ItemInput("f", "Pomiary", "kpl", D("1"), pricing_mode=PricingMode.FIXED_UNIT_PRICE,
                      fixed_unit_price=D("600"),
                      labor=[LaborLine("Pomiary", "h", D("4"), D("1"), D("80"))])
    r = calculate_estimate(est([calc, fixed]))
    assert r.surcharges[1].base_amount == D("400.00")  # tylko robocizna pozycji liczonej
    assert r.net == D("1542.00")
    fi = r.sections[0].items[1]
    assert fi.value == D("600.00")
    assert fi.margin == D("280.00")  # 600 − 320


def test_lump_sum():
    r = calculate_estimate(est([socket_item()], method=CalcMethod.LUMP_SUM, lump_sum_net=D("1000")))
    assert r.net == D("1000.00")
    assert r.lump_sum_adjustment == D("58.00")
    assert r.margin == D("265.00")


def test_unit_price_method_forces_fixed_prices():
    item = socket_item(pricing_mode=PricingMode.CALCULATED, fixed_unit_price=D("120"))
    r = calculate_estimate(est([item], method=CalcMethod.UNIT_PRICE))
    assert r.net == D("1200.00")


def test_crew_duration_and_workers():
    line = LaborLine("Montaż", "h", D("1"), D("1"), D("50"))
    item = ItemInput("i", "X", "h", D("40"), labor=[line])
    r = calculate_estimate(est([item], surcharges=[], crew=CrewSettings(crew_size=2, hours_per_day=D("8"),
                                                                         deadline_days=D("2"))))
    assert r.duration_days == D("2.5")
    assert r.workers_for_deadline == 3


def test_missing_price_warning():
    item = ItemInput("i", "X", "szt", D("1"),
                     materials=[MaterialLine("Gniazdo", "szt", D("1"), D("0"), price_missing=True)])
    r = calculate_estimate(est([item]))
    assert any("Brak ceny" in w for w in r.warnings)


def test_sums_are_consistent_across_sections():
    e = EstimateInput(
        sections=[SectionInput("a", "A", [socket_item("3")]), SectionInput("b", "B", [socket_item("7")])],
        surcharges=CONTRACTOR_SURCHARGES,
    )
    r = calculate_estimate(e)
    assert sum(s.value for s in r.sections) == r.net
    assert sum(s.direct_cost for s in r.sections) == r.direct_cost
    for c in "MRSTD":
        assert sum(s.costs[c] for s in r.sections) == r.costs[c]


def test_cable_length_not_equal_route():
    c = calculate_cable(CableInput(route_length=D("20"), runs=1, points=4, drop_per_point=D("1.5"),
                                   branches=2, branch_length=D("3"), end_allowance=D("0.3"),
                                   reserve_pct=D("10"), uses_conduit=True, fixing_spacing=D("0.5")))
    # na przewód: 20 + 2×3 + 4×1,5 + 7×0,3 = 34,1 ; ×1,1 = 37,51 → 38 m
    assert c.length_per_run == D("34.1")
    assert c.cable_length == D("38")
    assert c.conduit_length == D("32")  # 20 + 6 + 6
    assert c.fixings == 55  # trasa+odgałęzienia 26 m / 0,5 = 52 ; +1 początek ; +2 odgałęzienia


def test_cable_multiple_runs():
    c = calculate_cable(CableInput(route_length=D("10"), runs=3))
    assert c.cable_length == D("30")


def test_switchboard():
    r = calculate_switchboard(SwitchboardInput(
        devices=[SwitchboardDevice("MCB 1P", 12, D("1")), SwitchboardDevice("RCD 4P", 2, D("4")),
                 SwitchboardDevice("SPD", 1, D("4"))],
        rows=2, modules_per_row=12, reserve_pct=D("20")))
    assert r.modules_used == D("24")
    assert r.modules_required == D("28.8")
    assert r.enclosures == 2
