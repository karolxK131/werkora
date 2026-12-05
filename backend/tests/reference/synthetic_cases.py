"""Syntetyczne kosztorysy referencyjne S02–S13 (na prośbę Karola, 2026-12-05: „wypełnij go samodzielnie,
użyj fikcyjnych cen").

WSZYSTKIE CENY, STAWKI I NORMY SĄ FIKCYJNE. To nie są kosztorysy firmy i nie zastępują walidacji na
prawdziwych kosztorysach (E1-10b pozostaje otwarte do czasu dostarczenia danych rzeczywistych).

Wynik oczekiwany liczy tu NIEZALEŻNY rachunek kontrolny, napisany od zera na podstawie reguł opisanych
w docs/SILNIK.md (nie importuje app.engine i nie kopiuje jego kodu). Każdy krok rachunku jest zapisany
słownie w polu hand_calculation, więc można go sprawdzić kalkulatorem.

    python -m tests.reference.synthetic_cases            # zapisuje cases/S02..S13.json
    python -m tests.reference.synthetic_cases --xlsx DIR # dodatkowo wypełnione szablony XLSX
"""

from __future__ import annotations

import argparse
import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

CASES_DIR = Path(__file__).parent / "cases"
D = Decimal
GR = D("0.01")
H4 = D("0.0001")
SOURCE = "PRZYKŁAD SYNTETYCZNY – fikcyjne ceny, stawki i normy; NIE jest kosztorysem firmy"


def r2(x: Decimal) -> Decimal:
    return x.quantize(GR, rounding=ROUND_HALF_UP)


def fmt(x: Decimal, places: int = 2) -> str:
    q = D(1).scaleb(-places)
    s = f"{x.quantize(q, rounding=ROUND_HALF_UP):,.{places}f}"
    return s.replace(",", " ").replace(".", ",")


def num(x) -> str:
    """Liczba wejściowa bez zbędnych zer, z przecinkiem."""
    s = format(D(str(x)).normalize(), "f")
    return s.replace(".", ",")


# ---------------------------------------------------------------- rachunek kontrolny (z reguł SILNIK.md)

def hand(case: dict) -> tuple[dict, str]:
    """Liczy wynik według reguł z docs/SILNIK.md i zwraca (expected, opis kroków)."""
    surch = case.get("surcharges", [])
    vat_rate = D(case["project"]["vat_rate"])
    lump = case["project"].get("lump_sum_net")
    steps: list[str] = []
    tot = {k: D(0) for k in "MRSTD"}
    hours_total = D(0)
    net_items = D(0)
    pos = 0
    for sec in case["sections"]:
        for it in sec["items"]:
            pos += 1
            qty = D(it["quantity"])
            c = {k: D(0) for k in "MRSTD"}
            parts: dict[str, list[str]] = {k: [] for k in "MRSTD"}
            h_item = D(0)
            for comp in it["components"]:
                k = comp["kind"]
                qpu = D(comp.get("qty_per_unit", "1"))
                price = D(comp["unit_cost"])
                if k == "M":
                    w = D(comp.get("waste_pct", "0"))
                    c["M"] += qty * qpu * (1 + w / 100) * price
                    parts["M"].append(f"{num(qty)}×{num(qpu)}×{num(1 + w / 100)}×{num(price)}")
                elif k == "R":
                    norm = D(comp["norm_hours"])
                    h = qty * qpu * norm
                    h_item += h
                    c["R"] += h * price
                    parts["R"].append(f"{num(qty)}×{num(qpu)}×{num(norm)} h×{num(price)} zł/h")
                else:
                    c[k] += qty * qpu * price
                    parts[k].append(f"{num(qty)}×{num(qpu)}×{num(price)}")
            exact = dict(c)
            c = {k: r2(v) for k, v in c.items()}
            for k in "MRSTD":
                tot[k] += c[k]
            hours_total += h_item.quantize(H4, rounding=ROUND_HALF_UP)
            direct = sum(c.values(), D(0))
            desc = "; ".join(f"{k} = {' + '.join(parts[k])} = {num(exact[k])} ≈ {fmt(c[k])}"
                             for k in "MRSTD" if parts[k])
            line = f"P{pos} {it['name']} ({num(qty)} {it.get('unit', '')}): {desc}; koszt bezpośredni {fmt(direct)}"
            if h_item:
                line += f"; {num(h_item)} rbh"
            fixed = it.get("fixed_unit_price")
            if fixed not in (None, ""):
                up = r2(D(fixed))
                val = r2(up * qty)
                line += (f"; CENA STAŁA {fmt(up)} zł/{it.get('unit', '')} (poza podstawą narzutów, reguła M-01) "
                         f"→ wartość {num(qty)}×{fmt(up)} = {fmt(val)}")
            else:
                pool = dict(c)
                sh = []
                total_sh = D(0)
                for s in surch:
                    base = sum((pool[b] for b in s["base"]), D(0))
                    amt = base * D(s["pct"]) / 100
                    pool[s["code"]] = amt
                    total_sh += amt
                    sh.append(f"{s['code']} {num(D(s['pct']))}% × {'+'.join(s['base'])} ({num(base)}) = {num(amt)}")
                sell = direct + total_sh
                if qty > 0:
                    up = r2(sell / qty)
                    val = r2(up * qty)
                else:
                    up = val = D(0)
                if sh:
                    line += "; narzuty: " + "; ".join(sh)
                line += (f"; cena jedn. = {num(sell)} / {num(qty)} ≈ {fmt(up)}; wartość {num(qty)}×{fmt(up)} = {fmt(val)}"
                         if qty > 0 else "; ilość 0 → wartość 0,00")
            net_items += val
            steps.append(line)
    direct_total = sum(tot.values(), D(0))
    steps.append("Sumy: " + ", ".join(f"{k} {fmt(tot[k])}" for k in "MRSTD") + f"; koszty bezpośrednie {fmt(direct_total)}")
    if lump not in (None, ""):
        net = r2(D(lump))
        steps.append(f"Suma wartości pozycji {fmt(net_items)}; RYCZAŁT netto {fmt(net)} (korekta {fmt(net - net_items)})")
    else:
        net = net_items
        steps.append(f"Netto = suma wartości pozycji = {fmt(net)}")
    vat = r2(net * vat_rate / 100)
    steps.append(f"VAT {num(vat_rate)}% = {fmt(net)} × {num(vat_rate / 100)} ≈ {fmt(vat)}; brutto = {fmt(net + vat)}; "
                 f"roboczogodziny {num(hours_total)}")
    expected = {**{k: str(tot[k]) for k in "MRSTD"}, "direct_cost": str(direct_total), "net": str(net),
                "vat": str(vat), "gross": str(net + vat), "labor_hours": str(hours_total)}
    return expected, "\n".join(steps)


# ---------------------------------------------------------------- dane wejściowe (fikcyjne)

def m(name, unit, qpu, price, waste="0"):
    return {"kind": "M", "name": name, "unit": unit, "qty_per_unit": str(qpu), "waste_pct": str(waste),
            "unit_cost": str(price)}


def r(name, unit, norm, rate, qpu="1"):
    return {"kind": "R", "name": name, "unit": unit, "qty_per_unit": str(qpu), "norm_hours": str(norm),
            "unit_cost": str(rate)}


def o(kind, name, unit, qpu, price):
    return {"kind": kind, "name": name, "unit": unit, "qty_per_unit": str(qpu), "unit_cost": str(price)}


def item(name, unit, qty, comps, fixed=None):
    d = {"name": name, "unit": unit, "quantity": str(qty), "components": comps}
    if fixed is not None:
        d["fixed_unit_price"] = str(fixed)
    return d


def sc(code, name, pct, base, kind="profit"):
    return {"code": code, "name": name, "pct": str(pct), "base": base, "kind": kind}


EXEC = [sc("NM", "Narzut na materiały", 15, ["M"]), sc("NR", "Narzut na robociznę", 30, ["R"])]
EXEC4 = [sc("NM", "Narzut na materiały", 10, ["M"]), sc("NR", "Narzut na robociznę", 25, ["R"]),
         sc("NS", "Narzut na sprzęt", 10, ["S"]), sc("NT", "Narzut na transport", 5, ["T"])]
KOSZT_PL = [sc("KZ", "Koszty zakupu", 6, ["M"], "cost"), sc("KP", "Koszty pośrednie", 65, ["R", "S"], "cost"),
            sc("Z", "Zysk", 12, ["R", "S", "KP"], "profit")]

RAW = [
    ("S02", "Mieszkanie 48 m², osprzęt – narzuty wykonawcze, VAT 8%",
     "3 pozycje osprzętu, odpad 0% na sztukach i 3% na puszkach. Stawka 85 zł/h. Narzuty: NM 15% od M, NR 30% od R. "
     "VAT 8% (lokal mieszkalny – przyjęte założenie, nie porada podatkowa).",
     {"vat_rate": "8"}, EXEC,
     [("Osprzęt", [
         item("Gniazdo podwójne z uziemieniem p/t", "szt", 24, [m("Gniazdo 2x2P+Z", "szt", 1, "14.90"),
              m("Puszka p/t fi60", "szt", 1, "1.35", 3), r("Montaż gniazda z puszką", "szt", "0.45", 85)]),
         item("Łącznik pojedynczy p/t", "szt", 9, [m("Łącznik 1-bieg.", "szt", 1, "12.40"),
              m("Puszka p/t fi60", "szt", 1, "1.35", 3), r("Montaż łącznika z puszką", "szt", "0.40", 85)]),
         item("Punkt oświetleniowy", "pkt", 11, [m("Kostka WAGO 3x", "szt", 3, "0.95"),
              r("Wykonanie punktu", "pkt", "0.35", 85)]),
     ])]),
    ("S03", "Okablowanie – długości z ułamkami, odpad 5%, narzuty kosztorysowe PL",
     "Przewody w metrach z ułamkami, odpad 5%. Stawka 78,50 zł/h. Narzuty: Kz 6% od M (koszt), Kp 65% od R+S (koszt), "
     "Z 12% od R+S+Kp (zysk). VAT 23%.",
     {"vat_rate": "23"}, KOSZT_PL,
     [("Przewody", [
         item("Przewód YDYp 3x2,5 p/t", "m", "137.5", [m("YDYp 3x2,5", "m", 1, "4.37", 5),
              r("Układanie przewodu p/t", "m", "0.06", "78.50")]),
         item("Przewód YDYp 3x1,5 p/t", "m", "86.25", [m("YDYp 3x1,5", "m", 1, "2.89", 5),
              r("Układanie przewodu p/t", "m", "0.055", "78.50")]),
         item("Bruzdowanie ściany", "m", "42.7", [r("Bruzda bruzdownicą", "m", "0.12", "78.50"),
              o("S", "Bruzdownica – amortyzacja", "m", 1, "1.15")]),
     ])]),
    ("S04", "Rozdzielnica mieszkaniowa – M, R, S, T, D i cztery narzuty",
     "Jedna rozdzielnica i dostawa. Narzuty: NM 10%, NR 25%, NS 10%, NT 5%. VAT 23%.",
     {"vat_rate": "23"}, EXEC4,
     [("Rozdzielnica", [
         item("Rozdzielnica 2x12 modułów, kompletna", "kpl", 1, [
             m("Obudowa 2x12 p/t", "szt", 1, "189.00"), m("Wyłącznik RCD 4P 40A 30mA", "szt", 1, "164.50"),
             m("Wyłącznik nadprądowy B16 1P", "szt", 9, "13.80"), m("Wyłącznik nadprądowy B10 1P", "szt", 4, "13.80"),
             m("Szyna łączeniowa", "szt", 2, "21.40"), r("Montaż i okablowanie rozdzielnicy", "kpl", "4.5", 92),
             o("S", "Wkrętarka, zaciskarka – amortyzacja", "kpl", 1, "18.00")]),
         item("Dojazd i dostawa materiału", "kpl", 1, [o("T", "Transport (2 kursy × 34 km)", "km", 68, "1.15")]),
         item("Pomiary i protokół", "kpl", 1, [r("Pomiary instalacji", "kpl", 3, 92),
              o("D", "Wydruk protokołu i dokumentacji", "kpl", 1, "35.00")]),
     ])]),
    ("S05", "Rabat – narzut ujemny od wcześniejszych narzutów",
     "Narzuty NM 15%, NR 30%, potem rabat −5% od M+R+NM+NR (całej ceny). Stawka 80 zł/h. VAT 23%.",
     {"vat_rate": "23"}, EXEC + [sc("RAB", "Rabat dla klienta", -5, ["M", "R", "NM", "NR"])],
     [("Oświetlenie", [
         item("Oprawa LED natynkowa 36 W", "szt", 14, [m("Oprawa LED 36 W", "szt", 1, "119.00"),
              m("Kołki i wkręty", "kpl", 1, "1.80", 10), r("Montaż oprawy", "szt", "0.6", 80)]),
         item("Czujnik ruchu sufitowy", "szt", 3, [m("Czujnik ruchu 360°", "szt", 1, "64.90"),
              r("Montaż i ustawienie czujnika", "szt", "0.5", 80)]),
     ])]),
    ("S06", "Zaokrąglenie ceny jednostkowej – ilości niepodzielne",
     "Ilości 3, 7 i 13 szt. dają ceny jednostkowe z końcówką ułamkową; wartość = zaokrąglona cena jedn. × ilość, więc "
     "netto różni się od kosztów + narzutów (różnica z zaokrągleń). Narzuty NM 15%, NR 30%. VAT 23%.",
     {"vat_rate": "23"}, EXEC,
     [("Drobne", [
         item("Puszka natynkowa hermetyczna", "szt", 3, [m("Puszka IP65", "szt", 1, "7.33"),
              r("Montaż puszki", "szt", "0.27", "83.30")]),
         item("Złączka szynowa", "szt", 7, [m("Złączka 4 mm²", "szt", 1, "3.17"),
              r("Montaż złączki", "szt", "0.07", "83.30")]),
         item("Oznacznik przewodu", "szt", 13, [m("Oznacznik", "szt", 2, "0.41", 7),
              r("Opisanie przewodu", "szt", "0.03", "83.30")]),
     ])]),
    ("S07", "Pozycja z ceną stałą obok pozycji liczonych (reguła M-01)",
     "Pozycja 2 ma ręczną cenę jednostkową 450 zł/szt. Według obecnej reguły M-01 jej koszt wchodzi do sum M/R, ale nie do "
     "podstaw narzutów, a jej wartość = cena stała × ilość. Narzuty: Kz 6% od M (koszt), Kp 65% od R+S (koszt), Z 12% "
     "od R+S+Kp. VAT 23%. Przypadek dokumentuje regułę obecną; NIE jest jej akceptacją ani zmianą.",
     {"vat_rate": "23"}, KOSZT_PL,
     [("Instalacja", [
         item("Gniazdo siłowe 400 V 16 A", "szt", 2, [m("Gniazdo 5P 16A natynk.", "szt", 1, "42.60"),
              r("Montaż gniazda siłowego", "szt", "0.8", 88)]),
         item("Wymiana licznika – ryczałt podwykonawcy", "szt", 1, [o("D", "Usługa podwykonawcy", "szt", 1, "320.00")],
              fixed="450.00"),
         item("Przewód YDY 5x2,5 n/t", "m", 18, [m("YDY 5x2,5", "m", 1, "8.15", 5),
              r("Układanie przewodu n/t w korycie", "m", "0.08", 88)]),
     ])]),
    ("S08", "Wycena ryczałtowa – kwota wpisana ręcznie",
     "Kalkulacja jak zwykle, ale netto = ryczałt 9 800,00 zł; różnica do sumy pozycji to korekta ryczałtowa. "
     "Narzuty NM 15%, NR 30%. VAT 23%.",
     {"vat_rate": "23", "method": "lump_sum", "lump_sum_net": "9800.00"}, EXEC,
     [("Domek letniskowy", [
         item("Gniazdo podwójne n/t IP44", "szt", 12, [m("Gniazdo IP44", "szt", 1, "28.50"),
              r("Montaż gniazda n/t", "szt", "0.4", 85)]),
         item("Przewód YDY 3x2,5 n/t w rurce", "m", 140, [m("YDY 3x2,5", "m", 1, "4.05", 5),
              m("Rurka RL 20", "m", 1, "1.25", 5), r("Układanie przewodu w rurce", "m", "0.09", 85)]),
         item("Rozdzielnica 1x12 kompletna", "kpl", 1, [m("Rozdzielnica 1x12 z aparatami", "kpl", 1, "690.00"),
              r("Montaż rozdzielnicy", "kpl", 3, 85)]),
     ])]),
    ("S09", "Dom 140 m² – trzy sekcje, VAT 8%",
     "Trzy sekcje, różne stawki (85 i 95 zł/h). Narzuty NM 12%, NR 28%. VAT 8% (budownictwo mieszkaniowe – założenie).",
     {"vat_rate": "8"}, [sc("NM", "Narzut na materiały", 12, ["M"]), sc("NR", "Narzut na robociznę", 28, ["R"])],
     [("Parter", [
         item("Gniazdo podwójne p/t", "szt", 26, [m("Gniazdo 2x2P+Z", "szt", 1, "14.90"),
              m("Puszka p/t fi60", "szt", 1, "1.35", 3), r("Montaż gniazda", "szt", "0.45", 85)]),
         item("Punkt oświetleniowy", "pkt", 18, [m("Kostka WAGO 3x", "szt", 3, "0.95"), r("Punkt", "pkt", "0.35", 85)]),
      ]),
      ("Piętro", [
         item("Gniazdo podwójne p/t", "szt", 19, [m("Gniazdo 2x2P+Z", "szt", 1, "14.90"),
              m("Puszka p/t fi60", "szt", 1, "1.35", 3), r("Montaż gniazda", "szt", "0.45", 85)]),
         item("Przewód YDYp 3x2,5 p/t", "m", 310, [m("YDYp 3x2,5", "m", 1, "4.37", 5),
              r("Układanie p/t", "m", "0.06", 85)]),
      ]),
      ("Rozdzielnica i pomiary", [
         item("Rozdzielnica 3x12 kompletna", "kpl", 1, [m("Rozdzielnica 3x12 z aparatami", "kpl", 1, "1840.00"),
              r("Montaż rozdzielnicy", "kpl", 9, 95)]),
         item("Pomiary i protokół", "kpl", 1, [r("Pomiary", "kpl", 5, 95)]),
      ])]),
    ("S10", "Zaokrąglenie połówek w górę (0,005 → 0,01)",
     "Ceny dobrane tak, by składniki kończyły się na pół grosza: 1 × 10,125 = 10,125 → 10,13 (zaokrąglenie handlowe; "
     "zaokrąglenie bankowe dałoby 10,12). Norma 0,37 h, stawka 87,50 zł/h. Bez narzutów. VAT 23%.",
     {"vat_rate": "23"}, [],
     [("Test zaokrągleń", [
         item("Element A", "szt", 1, [m("Materiał A", "szt", 1, "10.125")]),
         item("Element B", "szt", 1, [r("Robota B", "szt", "0.37", "87.50")]),
         item("Element C", "szt", 3, [m("Materiał C", "szt", 1, "2.335"), r("Robota C", "szt", "0.02", "87.50")]),
     ])]),
    ("S11", "Pozycja o ilości 0 obok zwykłej",
     "Pozycja 2 ma ilość 0 (np. opcja nie zamówiona) – powinna dać 0,00 i nie psuć sum. Narzuty NM 15%, NR 30%. VAT 23%.",
     {"vat_rate": "23"}, EXEC,
     [("Opcje", [
         item("Dzwonek z transformatorem", "kpl", 1, [m("Zestaw dzwonkowy", "kpl", 1, "89.00"),
              r("Montaż dzwonka", "kpl", 1, 85)]),
         item("Wideodomofon (opcja)", "kpl", 0, [m("Zestaw wideodomofonu", "kpl", 1, "799.00"),
              r("Montaż wideodomofonu", "kpl", 3, 85)]),
     ])]),
    ("S12", "Hala – oświetlenie LED, podnośnik (S), transport (T), pomiary (D), narzuty kosztorysowe PL",
     "Wynajem podnośnika jako sprzęt w roboczogodzinach podnośnika na oprawę, transport w km, pomiary jako koszt "
     "dodatkowy. Narzuty: Kz 6% od M (koszt), Kp 65% od R+S (koszt), Z 12% od R+S+Kp. VAT 23%.",
     {"vat_rate": "23"}, KOSZT_PL,
     [("Oświetlenie hali", [
         item("Oprawa LED high-bay 150 W", "szt", 32, [m("Oprawa high-bay 150 W", "szt", 1, "389.00"),
              m("Zawiesie linkowe", "kpl", 1, "24.50"), r("Montaż oprawy na wysokości", "szt", "1.1", 95),
              o("S", "Podnośnik nożycowy – godzina", "h", "0.8", "62.00")]),
         item("Przewód YDY 3x2,5 w korycie", "m", 420, [m("YDY 3x2,5", "m", 1, "4.05", 4),
              m("Koryto 100x60 – udział", "m", "0.25", "38.40", 2), r("Układanie w korycie", "m", "0.07", 95)]),
         item("Logistyka i odbiór", "kpl", 1, [o("T", "Transport podnośnika (2 × 45 km)", "km", 90, "3.20"),
              o("D", "Pomiary oświetlenia i protokół", "kpl", 1, "650.00")]),
     ])]),
    ("S13", "Duże ilości – budynek wielorodzinny (klatka schodowa ×4)",
     "Duże ilości i kwoty (dziesiątki tysięcy zł). Stawka 82 zł/h. Narzuty NM 15%, NR 30%. VAT 8%.",
     {"vat_rate": "8"}, EXEC,
     [("Części wspólne", [
         item("Przewód YDYp 3x1,5 p/t", "m", 1250, [m("YDYp 3x1,5", "m", 1, "2.89", 5),
              r("Układanie p/t", "m", "0.055", 82)]),
         item("Oprawa LED z czujnikiem, klatka", "szt", 48, [m("Oprawa LED z czujnikiem", "szt", 1, "149.00"),
              r("Montaż oprawy", "szt", "0.5", 82)]),
         item("Oprawa awaryjna 1 h", "szt", 36, [m("Oprawa awaryjna", "szt", 1, "212.00"),
              r("Montaż oprawy awaryjnej", "szt", "0.6", 82)]),
     ])]),
]


def build() -> list[dict]:
    out = []
    for cid, title, assumptions, project, surcharges, sections in RAW:
        case = {"id": cid, "status": "synthetic", "source": f"{SOURCE}. {title}",
                "assumptions": assumptions, "hand_calculation": "",
                "project": {"method": "detailed", **project}, "surcharges": surcharges,
                "sections": [{"name": n, "items": its} for n, its in sections],
                "expected": {}, "tolerance": "0.00"}
        case["expected"], case["hand_calculation"] = hand(case)
        out.append(case)
    return out


def to_xlsx(case: dict, path: Path) -> None:
    """Wypełniony szablon XLSX (ten sam układ co SZABLON_KOSZTORYSU_REFERENCYJNEGO.xlsx)."""
    from .xlsx_template import make
    p = case["project"]
    data = {
        "id": case["id"], "source": case["source"], "author": "Claude, rachunek kontrolny wg docs/SILNIK.md, 2026-12-05",
        "vat_rate": p["vat_rate"], "method": "ryczałt" if p.get("method") == "lump_sum" else "szczegółowa",
        "lump_sum_net": p.get("lump_sum_net") or "", "assumptions": case["assumptions"],
        "hand_calculation": case["hand_calculation"], "tolerance": "0,00",
        "surcharges": [[s["code"], s["name"], float(s["pct"]), "+".join(s["base"]),
                        "koszt" if s["kind"] == "cost" else "zysk"] for s in case["surcharges"]],
        "items": [], "results": {k: float(v) for k, v in case["expected"].items()},
    }
    for sec in case["sections"]:
        first_in_sec = True
        for it in sec["items"]:
            for ci, c in enumerate(it["components"]):
                head = [sec["name"] if (first_in_sec and ci == 0) else None,
                        it["name"], it["unit"], float(it["quantity"]),
                        float(it["fixed_unit_price"]) if it.get("fixed_unit_price") else None] if ci == 0 \
                    else [None] * 5
                data["items"].append(head + [c["kind"], c["name"], c.get("unit", ""), float(c["qty_per_unit"]),
                                             float(c.get("waste_pct", 0)) if c["kind"] == "M" else None,
                                             float(c["unit_cost"]),
                                             float(c["norm_hours"]) if c["kind"] == "R" else None])
            first_in_sec = False
    make(path, data=data)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--xlsx", type=Path, help="katalog na wypełnione szablony XLSX")
    a = ap.parse_args(argv)
    for case in build():
        f = CASES_DIR / f"{case['id']}-syntetyczny.json"
        f.write_text(json.dumps(case, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"Zapisano {f.name}: netto {case['expected']['net']}, brutto {case['expected']['gross']}")
        if a.xlsx:
            a.xlsx.mkdir(parents=True, exist_ok=True)
            to_xlsx(case, a.xlsx / f"{case['id']}_SYNTETYCZNY.xlsx")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
