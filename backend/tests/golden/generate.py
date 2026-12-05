"""Generator przypadków złotych silnika (E1-10, ADR-011).

Uruchamiany RAZ na wersji odniesienia (commit 47f0388, MVP 0.1.0). Zapisuje wejście
silnika i pełny wynik do tests/golden/cases/*.json. Test test_golden.py sprawdza,
że każda późniejsza zmiana daje wynik identyczny co do grosza.

Ponowne wygenerowanie jest dozwolone TYLKO przy świadomej zmianie algorytmu,
po teście porównawczym i akceptacji (zasada 4) – nadpisanie wymaga flagi --force.

    python -m tests.golden.generate [--force]
"""

from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CASES = HERE / "cases"


def build_cases() -> dict[str, dict]:
    tmp = tempfile.mkdtemp()
    os.environ["DATABASE_URL"] = f"sqlite:///{tmp}/golden.db"
    os.environ.setdefault("SECRET_KEY", "golden-generator-only-0123456789abcdef")
    sys.path.insert(0, str(HERE.parents[1]))
    from app.db import Base, SessionLocal, engine
    from app.routers.settings import SURCHARGE_PRESETS
    from app.seed import ensure_admin, seed_base, seed_demo
    from app.services.estimate import project_to_dict

    Base.metadata.create_all(engine)
    db = SessionLocal()
    seed_base(db)
    u = ensure_admin(db, "golden@example.com", "Golden-Generator-1")
    p = seed_demo(db, u)
    db.commit()
    base = project_to_dict(p)
    db.close()

    def variant(fn) -> dict:
        d = copy.deepcopy(base)
        fn(d)
        return d

    def preset(name):
        return copy.deepcopy(SURCHARGE_PRESETS[name]["surcharges"])

    def kosztorysowy(d):
        d["project"]["surcharges"] = preset("kosztorysowy_pl")
        d["project"]["vat_rate"] = "23"

    def kp_rezerwa_rabat(d):
        s = preset("kp_rezerwa_marza")
        s.append({"code": "RAB", "name": "Rabat", "pct": "-3", "base": ["M", "R", "S", "T", "D", "KP", "REZ", "MK"],
                  "kind": "profit"})
        s[1]["enabled"] = False
        d["project"]["surcharges"] = s

    def fixed_prices(d):
        d["project"]["method"] = "individual"
        for i, s in enumerate(d["sections"]):
            if s["items"]:
                it = s["items"][0]
                it["pricing_mode"] = "fixed_unit_price"
                it["fixed_unit_price"] = f"{97 + i * 13}.37"

    def lump_sum(d):
        d["project"]["method"] = "lump_sum"
        d["project"]["lump_sum_net"] = "95000.00"

    def levels_conditions(d):
        lf = list(d["project"]["level_factors"])
        cf = list(d["project"]["condition_factors"])
        d["project"]["default_level"] = lf[-1] if lf else "standard"
        d["project"]["conditions"] = cf[:1]
        if len(d["sections"]) > 1:
            d["sections"][1]["difficulty_level"] = lf[0] if lf else None
            d["sections"][1]["conditions"] = cf[1:2]
        if d["sections"] and len(d["sections"][0]["items"]) > 1:
            it = d["sections"][0]["items"][1]
            it["inherit_conditions"] = False
            it["conditions"] = cf[-1:]

    def crew(d):
        d["project"]["crew_size"] = 3
        d["project"]["productivity"] = "0.85"
        d["project"]["hours_per_day"] = "7.5"
        d["project"]["deadline_days"] = "12"

    def extra_components(d):
        # sprzęt, transport (T), koszty dodatkowe (D), brak ceny, ułamkowe ilości i zaokrąglenia
        it = d["sections"][0]["items"][0]
        it["quantity"] = "3.333"
        common = {"waste_pct": "0", "price_missing": False, "price_date": None, "supplier_name": None,
                  "price_is_demo": True, "material_id": None, "catalog_no": None, "labor_norm_id": None,
                  "norm_hours": "0", "hours_by_level": {}, "trade_name": None, "cost_component": None}
        it["components"] += [
            {**common, "kind": "equipment", "name": "Podnośnik DEMO", "unit": "h", "qty_per_unit": "0.125",
             "unit_cost": "85.50"},
            {**common, "kind": "other", "name": "Transport DEMO", "unit": "kpl", "qty_per_unit": "0.333",
             "unit_cost": "41.17", "cost_component": "T"},
            {**common, "kind": "other", "name": "Utylizacja DEMO", "unit": "kpl", "qty_per_unit": "1",
             "unit_cost": "12.005", "cost_component": "D"},
            {**common, "kind": "material", "name": "Materiał bez ceny DEMO", "unit": "szt", "qty_per_unit": "2",
             "unit_cost": "0", "price_missing": True, "waste_pct": "5"},
        ]

    return {
        "demo_pl_wykonawczy": base,
        "demo_pl_kosztorysowy_vat23": variant(kosztorysowy),
        "demo_pl_kp_rezerwa_rabat": variant(kp_rezerwa_rabat),
        "demo_pl_ceny_stale": variant(fixed_prices),
        "demo_pl_ryczalt": variant(lump_sum),
        "demo_pl_poziomy_warunki": variant(levels_conditions),
        "demo_pl_brygada": variant(crew),
        "demo_pl_sprzet_transport_braki": variant(extra_components),
    }


def main() -> None:
    force = "--force" in sys.argv
    CASES.mkdir(exist_ok=True)
    cases = build_cases()
    from app.services.estimate import calculate_data

    for name, data in cases.items():
        f = CASES / f"{name}.json"
        if f.exists() and not force:
            print(f"pomijam {f.name} (istnieje; --force nadpisuje)")
            continue
        _, expected = calculate_data(data)
        f.write_text(json.dumps({"input": data, "expected": expected}, ensure_ascii=False, indent=1, default=str)
                     + "\n", encoding="utf-8")
        print(f"zapisano {f.name}: netto {expected['net']}, brutto {expected['gross']}")


if __name__ == "__main__":
    main()
