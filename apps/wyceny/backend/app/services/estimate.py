"""Adapter: dane projektu (ORM lub słownik wersji) -> wejście silnika -> wynik w formie JSON.

Jedyne miejsce, gdzie dane z bazy trafiają do silnika. PDF, Excel, API i dashboard
korzystają z wyniku tej funkcji, więc logika obliczeń nie jest powielana.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from .. import engine as E
from ..engine.rounding import q
from ..models import Project


def _d(v) -> Decimal:
    return q(v if v is not None else 0)


def _hours_by_level(c: dict) -> dict[str, Decimal]:
    return {k: _d(v) for k, v in (c.get("hours_by_level") or {}).items() if v is not None}


def project_to_dict(p: Project) -> dict[str, Any]:
    """Pełny, niezależny od bazy zapis projektu (używany też do wersji)."""
    return {
        "project": {
            "number": p.number,
            "name": p.name,
            "client_id": p.client_id,
            "client": {
                "name": p.client.name,
                "contact_person": p.client.contact_person,
                "email": p.client.email,
                "phone": p.client.phone,
                "address": p.client.address,
                "tax_id": p.client.tax_id,
            }
            if p.client
            else None,
            "investment_address": p.investment_address,
            "object_type": p.object_type,
            "installation_type": p.installation_type,
            "area_m2": str(p.area_m2) if p.area_m2 is not None else None,
            "floors": p.floors,
            "country": p.country,
            "currency": p.currency,
            "vat_rate": str(p.vat_rate),
            "deadline": p.deadline.isoformat() if p.deadline else None,
            "status": p.status,
            "notes": p.notes,
            "method": p.method,
            "lump_sum_net": str(p.lump_sum_net) if p.lump_sum_net is not None else None,
            "surcharges": p.surcharges or [],
            "level_factors": p.level_factors or {},
            "condition_factors": p.condition_factors or {},
            "default_level": p.default_level,
            "conditions": p.conditions or [],
            "crew_size": p.crew_size,
            "hours_per_day": str(p.hours_per_day),
            "productivity": str(p.productivity),
            "deadline_days": str(p.deadline_days) if p.deadline_days is not None else None,
            "offer_language": p.offer_language,
            "execution_time": p.execution_time,
            "payment_terms": p.payment_terms,
            "warranty_terms": p.warranty_terms,
            "exclusions": p.exclusions,
            "offer_notes": p.offer_notes,
            "scope_description": p.scope_description,
            "variant_name": p.variant_name,
        },
        "sections": [
            {
                "id": s.id,
                "name": s.name,
                "difficulty_level": s.difficulty_level,
                "conditions": s.conditions or [],
                "items": [
                    {
                        "id": it.id,
                        "name": it.name,
                        "unit": it.unit,
                        "quantity": str(it.quantity),
                        "quantity_formula": it.quantity_formula,
                        "pricing_mode": it.pricing_mode,
                        "fixed_unit_price": str(it.fixed_unit_price) if it.fixed_unit_price is not None else None,
                        "difficulty_level": it.difficulty_level,
                        "conditions": it.conditions or [],
                        "inherit_conditions": it.inherit_conditions,
                        "source_type": it.source_type,
                        "source_id": it.source_id,
                        "source_code": it.source_code,
                        "source_version": it.source_version,
                        "description": it.description,
                        "notes": it.notes,
                        "building": it.building,
                        "floor": it.floor,
                        "room": it.room,
                        "stage": it.stage,
                        "drawing": it.drawing,
                        "components": [
                            {
                                "kind": c.kind,
                                "name": c.name,
                                "unit": c.unit,
                                "qty_per_unit": str(c.qty_per_unit),
                                "waste_pct": str(c.waste_pct),
                                "unit_cost": str(c.unit_cost),
                                "price_missing": c.price_missing,
                                "price_date": c.price_date.isoformat() if c.price_date else None,
                                "supplier_name": c.supplier_name,
                                "price_is_demo": c.price_is_demo,
                                "material_id": c.material_id,
                                "catalog_no": c.catalog_no,
                                "labor_norm_id": c.labor_norm_id,
                                "norm_hours": str(c.norm_hours),
                                "hours_by_level": {k: str(v) for k, v in (c.hours_by_level or {}).items()},
                                "trade_name": c.trade_name,
                                "cost_component": c.cost_component,
                            }
                            for c in it.components
                        ],
                    }
                    for it in s.items
                ],
            }
            for s in p.sections
        ],
    }


def _labor_rate(c: dict, rates: dict[str, Decimal]) -> Decimal:
    # Stawka robocizny jest zapisana w komponencie (unit_cost) – kopia z chwili dodania.
    return _d(c.get("unit_cost"))


def dict_to_engine_input(data: dict[str, Any]) -> E.EstimateInput:
    p = data["project"]
    sections = []
    for s in data["sections"]:
        items = []
        for it in s["items"]:
            mats, labs, eqs, others = [], [], [], []
            for c in it["components"]:
                k = c["kind"]
                if k == "material":
                    mats.append(
                        E.MaterialLine(c["name"], c["unit"], _d(c["qty_per_unit"]), _d(c["unit_cost"]),
                                       _d(c.get("waste_pct")), bool(c.get("price_missing")))
                    )
                elif k == "labor":
                    labs.append(
                        E.LaborLine(c["name"], c["unit"], _d(c["qty_per_unit"]), _d(c["norm_hours"]),
                                    _labor_rate(c, {}), _hours_by_level(c), c.get("trade_name") or "")
                    )
                elif k == "equipment":
                    eqs.append(E.EquipmentLine(c["name"], c["unit"], _d(c["qty_per_unit"]), _d(c["unit_cost"]),
                                               bool(c.get("price_missing"))))
                elif k == "other":
                    others.append(
                        E.OtherCostLine(c["name"], c.get("cost_component") or "D", _d(c["qty_per_unit"]),
                                        _d(c["unit_cost"]))
                    )
            items.append(
                E.ItemInput(
                    id=str(it["id"]),
                    name=it["name"],
                    unit=it["unit"],
                    quantity=_d(it["quantity"]),
                    materials=mats,
                    labor=labs,
                    equipment=eqs,
                    other=others,
                    pricing_mode=E.PricingMode(it.get("pricing_mode") or "calculated"),
                    fixed_unit_price=_d(it["fixed_unit_price"]) if it.get("fixed_unit_price") is not None else None,
                    difficulty_level=it.get("difficulty_level") or None,
                    conditions=tuple(it.get("conditions") or ()),
                    inherit_conditions=it.get("inherit_conditions", True),
                )
            )
        sections.append(
            E.SectionInput(str(s["id"]), s["name"], items, s.get("difficulty_level") or None,
                           tuple(s.get("conditions") or ()))
        )

    surcharges = [
        E.Surcharge(
            code=x["code"],
            name=x["name"],
            pct=_d(x["pct"]),
            base=tuple(x["base"]),
            kind=x.get("kind", "profit"),
            enabled=x.get("enabled", True),
        )
        for x in (p.get("surcharges") or [])
    ]
    return E.EstimateInput(
        sections=sections,
        surcharges=surcharges,
        vat_rate=_d(p["vat_rate"]),
        level_factors={k: _d(v) for k, v in (p.get("level_factors") or {}).items()},
        condition_factors={k: _d(v) for k, v in (p.get("condition_factors") or {}).items()},
        default_level=p.get("default_level") or "standard",
        project_conditions=tuple(p.get("conditions") or ()),
        crew=E.CrewSettings(
            crew_size=int(p.get("crew_size") or 1),
            hours_per_day=_d(p.get("hours_per_day") or 8),
            productivity=_d(p.get("productivity") or 1),
            deadline_days=_d(p["deadline_days"]) if p.get("deadline_days") else None,
        ),
        method=E.CalcMethod(p.get("method") or "detailed"),
        lump_sum_net=_d(p["lump_sum_net"]) if p.get("lump_sum_net") else None,
    )


def _s(v) -> str:
    return str(v)


def result_to_json(r: E.EstimateResult) -> dict[str, Any]:
    def costs(c):
        return {k: _s(v) for k, v in c.items()}

    return {
        "sections": [
            {
                "id": s.id,
                "name": s.name,
                "costs": costs(s.costs),
                "direct_cost": _s(s.direct_cost),
                "labor_hours": _s(s.labor_hours),
                "value": _s(s.value),
                "margin": _s(s.margin),
                "items": [
                    {
                        "id": i.id,
                        "name": i.name,
                        "unit": i.unit,
                        "quantity": _s(i.quantity),
                        "costs": costs(i.costs),
                        "direct_cost": _s(i.direct_cost),
                        "labor_hours": _s(i.labor_hours),
                        "surcharges": {k: _s(v.quantize(Decimal("0.0001"))) for k, v in i.surcharges.items()},
                        "unit_price": _s(i.unit_price),
                        "value": _s(i.value),
                        "cost_total": _s(i.cost_total),
                        "margin": _s(i.margin),
                        "pricing_mode": i.pricing_mode,
                        "warnings": i.warnings,
                        "lines": [
                            {
                                "kind": l.kind,
                                "name": l.name,
                                "unit": l.unit,
                                "quantity": _s(l.quantity.quantize(Decimal("0.0001"))),
                                "unit_cost": _s(l.unit_cost),
                                "cost": _s(l.cost),
                                "hours": _s(l.hours),
                                "hours_per_unit": _s(l.hours_per_unit),
                                "factor": _s(l.factor.quantize(Decimal("0.0001"))),
                                "price_missing": l.price_missing,
                                "explanation": l.explanation,
                            }
                            for l in i.lines
                        ],
                    }
                    for i in s.items
                ],
            }
            for s in r.sections
        ],
        "costs": costs(r.costs),
        "direct_cost": _s(r.direct_cost),
        "surcharges": [
            {
                "code": s.code,
                "name": s.name,
                "pct": _s(s.pct),
                "base": list(s.base),
                "kind": s.kind,
                "base_amount": _s(s.base_amount),
                "amount": _s(s.amount),
            }
            for s in r.surcharges
        ],
        "calculated_net": _s(r.calculated_net),
        "rounding_diff": _s(r.rounding_diff),
        "lump_sum_adjustment": _s(r.lump_sum_adjustment),
        "fixed_adjustment": _s(r.fixed_adjustment),
        "net": _s(r.net),
        "vat_rate": _s(r.vat_rate),
        "vat": _s(r.vat),
        "gross": _s(r.gross),
        "cost_total": _s(r.cost_total),
        "margin": _s(r.margin),
        "margin_pct": _s(r.margin_pct),
        "markup_pct": _s(r.markup_pct),
        "labor_hours": _s(r.labor_hours),
        "duration_days": _s(r.duration_days),
        "workers_for_deadline": r.workers_for_deadline,
        "warnings": r.warnings,
    }


def calculate_data(data: dict[str, Any]) -> tuple[E.EstimateResult, dict[str, Any]]:
    r = E.calculate_estimate(dict_to_engine_input(data))
    return r, result_to_json(r)


def calculate_project(p: Project) -> tuple[E.EstimateResult, dict[str, Any]]:
    return calculate_data(project_to_dict(p))


def missing_prices(rj: dict[str, Any]) -> list[str]:
    """Pozycje z brakującą ceną materiału lub sprzętu albo zerową stawką robocizny (M-02, E1-14)."""
    out = []
    for s in rj["sections"]:
        for it in s["items"]:
            if it.get("pricing_mode") == "fixed_unit_price":
                continue  # cena podana ręcznie – koszt składników nie wpływa na cenę
            for ln in it["lines"]:
                zero_rate = ln["kind"] == "labor" and Decimal(ln["unit_cost"]) == 0
                if ln["price_missing"] or zero_rate:
                    what = {"material": "materiał", "equipment": "sprzęt", "labor": "stawka robocizny"}.get(
                        ln["kind"], ln["kind"])
                    out.append(f"{s['name']} / {it['name']}: {what} '{ln['name']}'")
    return out


def summary(rj: dict[str, Any]) -> dict[str, Any]:
    keys = ["costs", "direct_cost", "surcharges", "net", "vat", "gross", "cost_total", "margin", "margin_pct",
            "labor_hours", "duration_days", "rounding_diff", "lump_sum_adjustment"]
    return {k: rj[k] for k in keys}


def recalc_and_cache(p: Project) -> dict[str, Any]:
    """Przelicza projekt i zapisuje sumy w polach podręcznych projektu (dashboard, listy)."""
    r, rj = calculate_project(p)
    p.total_net = r.net
    p.total_gross = r.gross
    p.total_cost = r.cost_total
    p.total_margin = r.margin
    p.total_hours = r.labor_hours
    return rj
