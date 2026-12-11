"""Projekt testowy DOM 150 m² (pkt 24 zlecenia) – niezależne przeliczenie „ręczne”.

Ten test NIE używa silnika. Liczy wartości wprost z danych DEMO (seed_data) zwykłą
arytmetyką, tak jak zrobiłby to kosztorysant w arkuszu, i porównuje z wynikiem
programu (API -> silnik). Zgodność co do grosza potwierdza poprawność obliczeń.
"""

from decimal import ROUND_HALF_UP, Decimal as D

from sqlalchemy import select

from app import seed_data as S
from app.models import Project

C = D("0.01")


def r2(x: D) -> D:
    return x.quantize(C, rounding=ROUND_HALF_UP)


def hand_calc():
    price = {m[0]: D(m[6]) for m in S.MATERIALS}
    norms = {n[0]: (D(n[4]), n[7]) for n in S.LABOR_NORMS}
    rate = {t: D(v[0]) for t, v in S.TRADES.items()}
    sections = {}
    totals = {"M": D(0), "R": D(0), "h": D(0), "net": D(0), "cable_m": D(0)}
    for sec, items in S.DEMO_PROJECT.items():
        s_val = D(0)
        for code, qty in items:
            qty = D(qty)
            _n, _c, _u, _d, _t, mats, labs = S.ASSEMBLIES[code]
            m = r2(sum((qty * D(q) * (1 + D(w) / 100) * price[mc] for mc, q, w in mats), D(0)))
            hours = sum((qty * D(q) * norms[nc][0] for nc, q in labs), D(0))
            r = r2(sum((qty * D(q) * norms[nc][0] * rate[norms[nc][1]] for nc, q in labs), D(0)))
            # narzuty DEMO (preset „wykonawczy”): 20% od M, 35% od R
            sell = m + r + m * D("0.20") + r * D("0.35")
            unit_price = r2(sell / qty)
            value = r2(unit_price * qty)
            totals["M"] += m
            totals["R"] += r
            totals["h"] += hours
            totals["net"] += value
            s_val += value
            if sec == "Przewody":  # trasy przewodów (bez okablowania wewnątrz rozdzielnicy)
                totals["cable_m"] += sum((qty * D(q) for mc, q, w in mats if mc.startswith("PRZ-")), D(0))
        sections[sec] = s_val
    vat = r2(totals["net"] * D("0.08"))
    return sections, totals, vat


def test_demo_project_matches_hand_calculation(client, auth, db):
    p = db.scalar(select(Project).where(Project.is_demo.is_(True)))
    r = client.get(f"/api/projects/{p.id}", headers=auth)
    assert r.status_code == 200
    calc = r.json()["calculation"]
    sections, t, vat = hand_calc()

    assert D(calc["costs"]["M"]) == t["M"]
    assert D(calc["costs"]["R"]) == t["R"]
    assert D(calc["labor_hours"]) == t["h"].quantize(D("0.0001"))
    assert D(calc["net"]) == t["net"]
    assert D(calc["vat"]) == vat
    assert D(calc["gross"]) == t["net"] + vat
    for s in calc["sections"]:
        assert D(s["value"]) == sections[s["name"]], s["name"]
    # zakres z pkt 24: 500 m przewodów
    assert t["cable_m"] == D("500")
    # marża = netto − koszt
    assert D(calc["margin"]) == D(calc["net"]) - D(calc["cost_total"])
    assert not [w for w in calc["warnings"] if "Brak ceny" in w]
