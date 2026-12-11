"""Kosztorysy referencyjne (przegląd etapu 1, pkt 4; D-14, E1-10b).

Format przypadku (JSON) i przeliczenie go silnikiem aplikacji. Przypadek ma:
dane wejściowe, założenia, opis ręcznego obliczenia, wynik oczekiwany (policzony ręcznie
przez kosztorysanta), a raport dokłada wynik aplikacji i różnicę.

status: "real" – kosztorys dostarczony przez Karola, policzony ręcznie;
        "synthetic" – przykład techniczny (NIE jest kosztorysem firmy), tylko do sprawdzenia formatu.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from app import engine as E

CASES = Path(__file__).parent / "cases"
COMPARED = ("M", "R", "S", "T", "D", "direct_cost", "net", "vat", "gross", "labor_hours")
STATUSES = ("real", "synthetic")


class CaseError(ValueError):
    pass


def _d(v, field: str) -> Decimal:
    try:
        return Decimal(str(v).replace(",", ".").replace(" ", ""))
    except Exception:  # noqa: BLE001
        raise CaseError(f"{field}: niepoprawna liczba {v!r}") from None


def validate(case: dict) -> None:
    for k in ("id", "status", "source", "assumptions", "hand_calculation", "project", "sections", "expected"):
        if k not in case or case[k] in (None, "", [], {}):
            raise CaseError(f"{case.get('id', '?')}: brak pola '{k}'")
    if case["status"] not in STATUSES:
        raise CaseError(f"{case['id']}: status musi być jednym z {STATUSES}")
    if not any(k in case["expected"] for k in COMPARED):
        raise CaseError(f"{case['id']}: wynik oczekiwany nie zawiera żadnej z wartości {COMPARED}")


def to_engine(case: dict) -> E.EstimateInput:
    p = case["project"]
    sections = []
    for si, s in enumerate(case["sections"]):
        items = []
        for ii, it in enumerate(s["items"]):
            mats, labs, eqs, oth = [], [], [], []
            for c in it.get("components", []):
                k, name = c["kind"].upper(), c["name"]
                qpu = _d(c.get("qty_per_unit", 1), f"{name}.qty_per_unit")
                cost = _d(c.get("unit_cost", 0), f"{name}.unit_cost")
                if k == "M":
                    mats.append(E.MaterialLine(name, c.get("unit", ""), qpu, cost,
                                               _d(c.get("waste_pct", 0), f"{name}.waste_pct")))
                elif k == "R":
                    labs.append(E.LaborLine(name, c.get("unit", ""), qpu, _d(c.get("norm_hours", 0),
                                                                              f"{name}.norm_hours"), cost, {}, ""))
                elif k == "S":
                    eqs.append(E.EquipmentLine(name, c.get("unit", ""), qpu, cost))
                elif k in ("T", "D"):
                    oth.append(E.OtherCostLine(name, k, qpu, cost))
                else:
                    raise CaseError(f"{case['id']}: składnik '{name}' ma rodzaj {k}; dozwolone M, R, S, T, D")
            fixed = it.get("fixed_unit_price")
            items.append(E.ItemInput(
                id=f"{si}.{ii}", name=it["name"], unit=it.get("unit", ""), quantity=_d(it["quantity"], it["name"]),
                materials=mats, labor=labs, equipment=eqs, other=oth,
                pricing_mode=E.PricingMode.FIXED_UNIT_PRICE if fixed not in (None, "") else E.PricingMode.CALCULATED,
                fixed_unit_price=_d(fixed, f"{it['name']}.fixed_unit_price") if fixed not in (None, "") else None))
        sections.append(E.SectionInput(str(si), s["name"], items))
    surch = [E.Surcharge(x["code"], x.get("name", x["code"]), _d(x["pct"], x["code"]), tuple(x["base"]),
                         x.get("kind", "profit")) for x in case.get("surcharges", [])]
    lump = p.get("lump_sum_net")
    return E.EstimateInput(
        sections=sections, surcharges=surch, vat_rate=_d(p.get("vat_rate", 23), "vat_rate"),
        method=E.CalcMethod(p.get("method") or "detailed"),
        lump_sum_net=_d(lump, "lump_sum_net") if lump not in (None, "") else None)


def compare(case: dict) -> list[dict]:
    validate(case)
    r = E.calculate_estimate(to_engine(case))
    app = {**{k: r.costs[k] for k in ("M", "R", "S", "T", "D")}, "direct_cost": r.direct_cost, "net": r.net,
           "vat": r.vat, "gross": r.gross, "labor_hours": r.labor_hours}
    tol = _d(case.get("tolerance", "0.00"), "tolerance")
    rows = []
    for k in COMPARED:
        if k in case["expected"] and case["expected"][k] not in (None, ""):
            exp = _d(case["expected"][k], f"expected.{k}")
            diff = app[k] - exp
            rows.append({"value": k, "expected": exp, "app": app[k], "diff": diff, "ok": abs(diff) <= tol})
    return rows


def load_cases() -> list[dict]:
    return [json.loads(f.read_text(encoding="utf-8")) for f in sorted(CASES.glob("*.json"))]


def report_markdown() -> str:
    lines = ["# Raport kosztorysów referencyjnych", "",
             "| Przypadek | Status | Wartość | Oczekiwany (ręcznie) | Aplikacja | Różnica |", "|---|---|---|---|---|---|"]
    for c in load_cases():
        for row in compare(c):
            lines.append(f"| {c['id']} | {c['status']} | {row['value']} | {row['expected']} | {row['app']} | "
                         f"{row['diff']}{'' if row['ok'] else ' ⚠'} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    print(report_markdown())
