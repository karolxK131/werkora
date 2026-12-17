"""Główna kalkulacja kosztorysu.

Zasady (opisane też w docs/SILNIK.md):
* Koszty bezpośrednie pozycji (M, R, S, T, D) są zaokrąglane do 0,01 na poziomie
  pozycji. Sumy sekcji i projektu są sumami zaokrąglonych wartości pozycji,
  więc zestawienia zawsze się sumują.
* Narzuty liczone są po kolei. Podstawa każdego narzutu to wybrane składniki
  kosztów i/lub wcześniejsze narzuty. Odwołanie do narzutu późniejszego lub
  samego siebie jest błędem (brak cykli => brak podwójnego naliczania).
* Udział pozycji w narzucie = podstawa pozycji × %. Narzuty są liniowe, więc
  suma udziałów = narzut całkowity (bez zaokrągleń pośrednich).
* Cena jednostkowa = (koszt bezpośredni + udziały w narzutach) / ilość,
  zaokrąglona do 0,01. Wartość pozycji = cena jednostkowa × ilość.
  Cena netto projektu = suma wartości pozycji. Różnica względem
  „koszt + narzuty” jest pokazywana jawnie jako różnica z zaokrągleń.
* Pozycje z ręczną ceną jednostkową nie wchodzą do podstaw narzutów.
* VAT liczony od ceny netto projektu.
"""

from __future__ import annotations

import math
from decimal import Decimal

from .labor import effective_hours_per_unit
from .models import (
    DIRECT_COMPONENTS,
    CalcMethod,
    EstimateInput,
    EstimateResult,
    ItemInput,
    ItemResult,
    LineResult,
    PricingMode,
    SectionInput,
    SectionResult,
    Surcharge,
    SurchargeResult,
)
from .rounding import hours, money, q

ZERO = Decimal("0")
HUNDRED = Decimal("100")


def _validate_surcharges(surcharges: list[Surcharge]) -> None:
    seen: set[str] = set()
    for s in surcharges:
        if s.code in DIRECT_COMPONENTS:
            raise ValueError(f"Kod narzutu '{s.code}' jest zarezerwowany dla składnika kosztów")
        if s.code in seen:
            raise ValueError(f"Zduplikowany kod narzutu '{s.code}'")
        if not s.base:
            raise ValueError(f"Narzut '{s.name}' nie ma określonej podstawy")
        for b in s.base:
            if b not in DIRECT_COMPONENTS and b not in seen:
                raise ValueError(
                    f"Narzut '{s.name}': podstawa '{b}' musi być składnikiem kosztów "
                    f"albo wcześniejszym narzutem"
                )
        if len(set(s.base)) != len(s.base):
            raise ValueError(f"Narzut '{s.name}': podstawa zawiera powtórzenia (podwójne naliczenie)")
        if s.kind not in ("cost", "profit"):
            raise ValueError(f"Narzut '{s.name}': nieznany rodzaj '{s.kind}'")
        seen.add(s.code)


def _calc_item(
    item: ItemInput,
    section: SectionInput,
    est: EstimateInput,
) -> tuple[ItemResult, dict[str, Decimal]]:
    qty = q(item.quantity)
    warnings: list[str] = []
    if qty < 0:
        raise ValueError(f"Pozycja '{item.name}': ilość nie może być ujemna")

    level = item.difficulty_level or section.difficulty_level or est.default_level
    if item.inherit_conditions:
        conditions = tuple(set(est.project_conditions) | set(section.conditions) | set(item.conditions))
    else:
        conditions = tuple(set(item.conditions))
    for c in conditions:
        if c not in est.condition_factors:
            warnings.append(f"Nieznany warunek '{c}' – przyjęto współczynnik 1")
    if level not in est.level_factors and not any(level in l.hours_by_level for l in item.labor):
        if level != "standard":
            warnings.append(f"Nieznany poziom trudności '{level}' – przyjęto współczynnik 1")

    lines: list[LineResult] = []
    exact = {c: ZERO for c in DIRECT_COMPONENTS}
    total_hours = ZERO

    for m in item.materials:
        mult = Decimal("1") + q(m.waste_pct) / HUNDRED
        line_qty = qty * q(m.qty_per_unit) * mult
        cost = line_qty * q(m.unit_cost)
        exact["M"] += cost
        if m.price_missing:
            warnings.append(f"Brak ceny materiału '{m.name}'")
        lines.append(
            LineResult(
                kind="material",
                name=m.name,
                unit=m.unit,
                quantity=line_qty,
                unit_cost=q(m.unit_cost),
                cost=money(cost),
                factor=mult,
                price_missing=m.price_missing,
                explanation=f"{qty} × {m.qty_per_unit} × (1 + {m.waste_pct}%) × {m.unit_cost}",
            )
        )

    for l in item.labor:
        hpu, factor, expl = effective_hours_per_unit(
            l, level, est.level_factors, conditions, est.condition_factors, est.crew.productivity
        )
        act_qty = qty * q(l.qty_per_unit)
        h = act_qty * hpu
        cost = h * q(l.rate)
        total_hours += h
        exact["R"] += cost
        if q(l.rate) == 0:
            warnings.append(f"Stawka godzinowa = 0 dla czynności '{l.name}'")
        lines.append(
            LineResult(
                kind="labor",
                name=l.name,
                unit=l.unit,
                quantity=act_qty,
                unit_cost=q(l.rate),
                cost=money(cost),
                hours=hours(h),
                hours_per_unit=hours(hpu),
                factor=factor,
                explanation=f"{act_qty} {l.unit} × ({expl}) × {l.rate}/h",
            )
        )

    for e in item.equipment:
        e_qty = qty * q(e.qty_per_unit)
        cost = e_qty * q(e.unit_cost)
        exact["S"] += cost
        if e.price_missing:
            warnings.append(f"Brak ceny sprzętu '{e.name}' (brak ceny w walucie projektu) – przyjęto 0")
        lines.append(
            LineResult(kind="equipment", name=e.name, unit=e.unit, quantity=e_qty,
                       unit_cost=q(e.unit_cost), cost=money(cost), price_missing=e.price_missing,
                       explanation=f"{qty} × {e.qty_per_unit} × {e.unit_cost}")
        )

    for o in item.other:
        if o.component not in ("T", "D"):
            raise ValueError(f"Koszt '{o.name}': składnik musi być T lub D")
        o_qty = qty * q(o.qty_per_unit)
        cost = o_qty * q(o.unit_cost)
        exact[o.component] += cost
        lines.append(
            LineResult(kind="other", name=o.name, unit=o.component, quantity=o_qty,
                       unit_cost=q(o.unit_cost), cost=money(cost),
                       explanation=f"{qty} × {o.qty_per_unit} × {o.unit_cost}")
        )

    costs = {c: money(v) for c, v in exact.items()}
    direct = sum(costs.values(), ZERO)

    result = ItemResult(
        id=item.id,
        name=item.name,
        unit=item.unit,
        quantity=qty,
        lines=lines,
        costs=costs,
        direct_cost=direct,
        labor_hours=hours(total_hours),
        surcharges={},
        unit_price=ZERO,
        value=ZERO,
        cost_total=direct,
        margin=ZERO,
        pricing_mode=item.pricing_mode.value,
        warnings=warnings,
    )
    return result, costs


def _apply_surcharges_to_item(
    costs: dict[str, Decimal], surcharges: list[Surcharge]
) -> dict[str, Decimal]:
    amounts: dict[str, Decimal] = {}
    pool = dict(costs)
    for s in surcharges:
        if not s.enabled:
            amounts[s.code] = ZERO
            pool[s.code] = ZERO
            continue
        base = sum((pool[b] for b in s.base), ZERO)
        amt = base * q(s.pct) / HUNDRED
        amounts[s.code] = amt
        pool[s.code] = amt
    return amounts


def calculate_estimate(est: EstimateInput) -> EstimateResult:
    _validate_surcharges(est.surcharges)
    surcharge_kind = {s.code: s.kind for s in est.surcharges}

    section_results: list[SectionResult] = []
    all_warnings: list[str] = []
    totals = {c: ZERO for c in DIRECT_COMPONENTS}
    calc_costs = {c: ZERO for c in DIRECT_COMPONENTS}  # tylko pozycje liczone (podstawy narzutów)
    total_hours = ZERO
    calculated_net = ZERO
    fixed_value = ZERO
    fixed_cost = ZERO  # koszt bezpośredni pozycji z ręczną ceną
    cost_total_items = ZERO

    for section in est.sections:
        items_res: list[ItemResult] = []
        s_costs = {c: ZERO for c in DIRECT_COMPONENTS}
        s_hours = ZERO
        s_value = ZERO
        s_margin = ZERO
        for item in section.items:
            res, costs = _calc_item(item, section, est)
            for c in DIRECT_COMPONENTS:
                s_costs[c] += costs[c]
            s_hours += res.labor_hours

            fixed = item.pricing_mode == PricingMode.FIXED_UNIT_PRICE or est.method == CalcMethod.UNIT_PRICE
            if fixed:
                if item.fixed_unit_price is None:
                    res.warnings.append("Brak ręcznej ceny jednostkowej – przyjęto 0")
                res.pricing_mode = PricingMode.FIXED_UNIT_PRICE.value
                res.unit_price = money(item.fixed_unit_price or 0)
                res.surcharges = {s.code: ZERO for s in est.surcharges}
                res.value = money(res.unit_price * res.quantity)
                res.cost_total = res.direct_cost
                fixed_value += res.value
                fixed_cost += res.direct_cost
            else:
                for c in DIRECT_COMPONENTS:
                    calc_costs[c] += costs[c]
                shares = _apply_surcharges_to_item(costs, est.surcharges)
                res.surcharges = shares
                exact_sell = res.direct_cost + sum(shares.values(), ZERO)
                if res.quantity > 0:
                    res.unit_price = money(exact_sell / res.quantity)
                    res.value = money(res.unit_price * res.quantity)
                else:
                    res.unit_price = ZERO
                    res.value = ZERO
                cost_share = sum((v for k, v in shares.items() if surcharge_kind[k] == "cost"), ZERO)
                res.cost_total = money(res.direct_cost + cost_share)
                calculated_net += res.value
            res.margin = res.value - res.cost_total
            cost_total_items += res.cost_total
            s_value += res.value
            s_margin += res.margin
            all_warnings.extend(f"{section.name} / {item.name}: {w}" for w in res.warnings)
            items_res.append(res)

        for c in DIRECT_COMPONENTS:
            totals[c] += s_costs[c]
        total_hours += s_hours
        section_results.append(
            SectionResult(
                id=section.id,
                name=section.name,
                items=items_res,
                costs=s_costs,
                direct_cost=sum(s_costs.values(), ZERO),
                labor_hours=hours(s_hours),
                value=s_value,
                margin=s_margin,
            )
        )

    # Narzuty na poziomie projektu (od podstaw z pozycji liczonych)
    pool = dict(calc_costs)
    surcharge_results: list[SurchargeResult] = []
    for s in est.surcharges:
        base_amount = sum((pool[b] for b in s.base), ZERO)
        amount = money(base_amount * q(s.pct) / HUNDRED) if s.enabled else ZERO
        pool[s.code] = amount
        surcharge_results.append(
            SurchargeResult(code=s.code, name=s.name, pct=q(s.pct), base=s.base, kind=s.kind,
                            base_amount=money(base_amount), amount=amount)
        )

    calc_direct = sum(calc_costs.values(), ZERO)
    surcharge_total = sum((r.amount for r in surcharge_results), ZERO)
    rounding_diff = calculated_net - (calc_direct + surcharge_total)
    items_net = calculated_net + fixed_value

    lump_adj = ZERO
    if est.method == CalcMethod.LUMP_SUM:
        if est.lump_sum_net is None:
            all_warnings.append("Wycena ryczałtowa bez podanej kwoty ryczałtu – użyto wartości wyliczonej")
            net = items_net
        else:
            net = money(est.lump_sum_net)
            lump_adj = net - items_net
    else:
        net = items_net

    vat_rate = q(est.vat_rate)
    vat = money(net * vat_rate / HUNDRED)
    gross = net + vat

    direct_cost = sum(totals.values(), ZERO)
    cost_surcharges = sum((r.amount for r in surcharge_results if r.kind == "cost"), ZERO)
    cost_total = direct_cost + cost_surcharges
    margin = net - cost_total
    margin_pct = money(margin / net * HUNDRED) if net else ZERO
    markup_pct = money(margin / cost_total * HUNDRED) if cost_total else ZERO

    crew = est.crew
    total_hours = hours(total_hours)
    crew_size = max(int(crew.crew_size or 1), 1)
    hpd = q(crew.hours_per_day) or Decimal("8")
    duration = (total_hours / (crew_size * hpd)).quantize(Decimal("0.1")) if total_hours else ZERO
    workers = None
    if crew.deadline_days:
        workers = max(1, math.ceil(total_hours / (q(crew.deadline_days) * hpd))) if total_hours else 0

    return EstimateResult(
        sections=section_results,
        costs=totals,
        direct_cost=direct_cost,
        surcharges=surcharge_results,
        calculated_net=items_net,
        rounding_diff=rounding_diff,
        lump_sum_adjustment=lump_adj,
        net=net,
        vat_rate=vat_rate,
        vat=vat,
        gross=gross,
        cost_total=cost_total,
        margin=margin,
        margin_pct=margin_pct,
        markup_pct=markup_pct,
        labor_hours=total_hours,
        duration_days=duration,
        workers_for_deadline=workers,
        warnings=all_warnings,
        fixed_adjustment=fixed_value - fixed_cost,
    )
