"""Eksport kosztorysu do Excela. Wewnętrzny dokument – zawiera koszty i marże."""

from __future__ import annotations

import io
import re
from collections import OrderedDict
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .safe import xlsx_append

HEAD = Font(bold=True, color="FFFFFF")
FILL = PatternFill("solid", fgColor="1F4E79")
SEC = PatternFill("solid", fgColor="E8EEF4")
NUM = "#,##0.00"
METHOD_PL = {"detailed": "kalkulacja szczegółowa", "simplified": "kalkulacja uproszczona",
             "lump_sum": "wycena ryczałtowa", "unit_price": "według cen jednostkowych",
             "individual": "wycena indywidualna"}
UNIT_PL = {"T": "transport", "D": "koszt dodatkowy"}  # pozycje „inne” mają w j.m. kod składnika kosztów


_NUM = re.compile(r"\d+(?:\.\d+)?(?:E-\d+)?")


def _clean_expl(text: str) -> str:
    """Opis obliczeń z silnika: liczby bez notacji naukowej i zbędnych zer ('0E-8' → '0', '25.5000' → '25,5')."""
    def one(m):
        d = Decimal(m.group(0)).normalize()
        return format(d if d != 0 else Decimal(0), "f").replace(".", ",")

    return _NUM.sub(one, text)


def _pct(v) -> str:
    """Stawka z silnika ('23.0000') jako czytelny tekst ('23')."""
    d = Decimal(str(v)).normalize()
    return format(d, "f")


def _n(v) -> float:
    # Excel przechowuje liczby jako float – wartości są już zaokrąglone przez silnik
    return float(Decimal(str(v)))


def _header(ws, cols):
    xlsx_append(ws, cols)
    for c in ws[ws.max_row]:
        c.font, c.fill = HEAD, FILL
        c.alignment = Alignment(wrap_text=True, vertical="center")


def _widths(ws, widths):
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w


def build_estimate_xlsx(data: dict, calc: dict) -> bytes:
    p = data["project"]
    cur = p["currency"]
    wb = Workbook()

    ws = wb.active
    ws.title = "Kosztorys"
    xlsx_append(ws, [f"Kosztorys: {p['number']} – {p['name']}"])
    ws["A1"].font = Font(bold=True, size=13)
    xlsx_append(ws, [f"Klient: {(p.get('client') or {}).get('name', '')}", "", f"Waluta: {cur}",
               f"Metoda: {METHOD_PL.get(p.get('method'), p.get('method'))}"])
    xlsx_append(ws, [])
    cols = ["Lp.", "Pozycja", "Ilość", "J.m.", "Materiały (M)", "Robocizna (R)", "Sprzęt (S)", "Transport (T)",
            "Dodatkowe (D)", "Koszt bezpośredni", "Roboczogodziny", "Cena jedn. netto", "Wartość netto",
            "Koszt całkowity", "Marża", "Kondygnacja", "Pomieszczenie", "Uwagi/ostrzeżenia"]
    _header(ws, cols)
    loc = {str(it["id"]): it for s in data["sections"] for it in s["items"]}
    for si, s in enumerate(calc["sections"], 1):
        xlsx_append(ws, [si, s["name"], None, None, _n(s["costs"]["M"]), _n(s["costs"]["R"]), _n(s["costs"]["S"]),
                   _n(s["costs"]["T"]), _n(s["costs"]["D"]), _n(s["direct_cost"]), _n(s["labor_hours"]), None,
                   _n(s["value"]), None, _n(s["margin"])])
        for c in ws[ws.max_row]:
            c.fill = SEC
            c.font = Font(bold=True)
        for ii, it in enumerate(s["items"], 1):
            src = loc.get(it["id"], {})
            xlsx_append(ws, [f"{si}.{ii}", it["name"], _n(it["quantity"]), it["unit"], _n(it["costs"]["M"]),
                       _n(it["costs"]["R"]), _n(it["costs"]["S"]), _n(it["costs"]["T"]), _n(it["costs"]["D"]),
                       _n(it["direct_cost"]), _n(it["labor_hours"]), _n(it["unit_price"]), _n(it["value"]),
                       _n(it["cost_total"]), _n(it["margin"]), src.get("floor", ""), src.get("room", ""),
                       "; ".join(it["warnings"])])
    xlsx_append(ws, [])
    xlsx_append(ws, ["", "RAZEM", None, None, _n(calc["costs"]["M"]), _n(calc["costs"]["R"]), _n(calc["costs"]["S"]),
               _n(calc["costs"]["T"]), _n(calc["costs"]["D"]), _n(calc["direct_cost"]), _n(calc["labor_hours"]),
               None, _n(calc["calculated_net"]), _n(calc["cost_total"]), _n(calc["margin"])])
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    for row in ws.iter_rows(min_row=5, min_col=5, max_col=15):
        for c in row:
            c.number_format = NUM
    _widths(ws, [7, 48, 9, 6, 13, 13, 11, 11, 11, 14, 11, 13, 14, 14, 12, 12, 14, 40])
    ws.freeze_panes = "C5"

    # podsumowanie
    s2 = wb.create_sheet("Podsumowanie")
    _header(s2, ["Element", "Podstawa", "%", f"Kwota [{cur}]"])
    names = {"M": "Koszt zakupu materiałów", "R": "Koszt robocizny", "S": "Koszt sprzętu",
             "T": "Koszty transportu", "D": "Koszty dodatkowe"}
    for k, n in names.items():
        xlsx_append(s2, [n, "", None, _n(calc["costs"][k])])
    xlsx_append(s2, ["Koszty bezpośrednie razem", "", None, _n(calc["direct_cost"])])
    for x in calc["surcharges"]:
        xlsx_append(s2, [f"{x['name']} ({'koszt' if x['kind'] == 'cost' else 'zysk/marża'})",
                   f"{'+'.join(x['base'])} = {x['base_amount']}", _n(x["pct"]), _n(x["amount"])])
    # Pozycje z ręczną ceną nie wchodzą do podstaw narzutów – ich cena może różnić się od kosztu; bez tej linii
    # koszty + narzuty nie sumowałyby się do ceny netto
    if Decimal(calc.get("fixed_adjustment") or 0) != 0:
        xlsx_append(s2, ["Pozycje z ręczną ceną (cena minus koszt, bez narzutów)", "", None,
                         _n(calc["fixed_adjustment"])])
    xlsx_append(s2, ["Różnica z zaokrągleń cen jednostkowych", "", None, _n(calc["rounding_diff"])])
    if Decimal(calc["lump_sum_adjustment"]) != 0:
        xlsx_append(s2, ["Korekta do ceny ryczałtowej", "", None, _n(calc["lump_sum_adjustment"])])
    xlsx_append(s2, ["Cena netto", "", None, _n(calc["net"])])
    xlsx_append(s2, [f"VAT {_pct(calc['vat_rate'])}%", "", None, _n(calc["vat"])])
    xlsx_append(s2, ["Cena brutto", "", None, _n(calc["gross"])])
    xlsx_append(s2, [])
    xlsx_append(s2, ["Koszt całkowity (bezpośredni + narzuty kosztowe)", "", None, _n(calc["cost_total"])])
    xlsx_append(s2, ["Marża", "", _n(calc["margin_pct"]), _n(calc["margin"])])
    xlsx_append(s2, ["Roboczogodziny", "", None, _n(calc["labor_hours"])])
    xlsx_append(s2, ["Czas realizacji [dni robocze]", "", None, _n(calc["duration_days"])])
    if p.get("area_m2") and Decimal(p["area_m2"]) > 0:
        xlsx_append(s2, ["Cena netto na m²", "", None, round(_n(Decimal(calc["net"]) / Decimal(p["area_m2"])), 2)])
    for row in s2.iter_rows(min_row=2, min_col=4, max_col=4):
        for c in row:
            c.number_format = NUM
    _widths(s2, [48, 30, 8, 16])

    # zestawienie materiałów (lista zakupowa)
    s3 = wb.create_sheet("Zestawienie materiałów")
    _header(s3, ["Materiał", "Nr katalogowy", "J.m.", "Ilość", f"Cena zakupu [{cur}]", f"Wartość [{cur}]",
                 "Dostawca", "Data ceny", "Dane demo"])
    agg: OrderedDict = OrderedDict()
    comp_by_item = {str(it["id"]): it["components"] for s in data["sections"] for it in s["items"]}
    for s in calc["sections"]:
        for it in s["items"]:
            comps = [c for c in comp_by_item.get(it["id"], []) if c["kind"] == "material"]
            lines = [l for l in it["lines"] if l["kind"] == "material"]
            for c, l in zip(comps, lines):
                key = (c.get("material_id") or c["name"], c["unit_cost"], c.get("supplier_name"))
                a = agg.setdefault(key, {"name": c["name"], "catalog": c.get("catalog_no", ""), "unit": c["unit"],
                                         "qty": Decimal("0"), "cost": Decimal("0"), "price": c["unit_cost"],
                                         "supplier": c.get("supplier_name", ""), "date": c.get("price_date") or "",
                                         "demo": c.get("price_is_demo")})
                a["qty"] += Decimal(l["quantity"])
                a["cost"] += Decimal(l["cost"])
    for a in agg.values():
        xlsx_append(s3, [a["name"], a["catalog"], a["unit"], _n(a["qty"]), _n(a["price"]), _n(a["cost"]), a["supplier"],
                   (a["date"] or "")[:10], "TAK" if a["demo"] else ""])
    for row in s3.iter_rows(min_row=2, min_col=4, max_col=6):
        for c in row:
            c.number_format = NUM
    _widths(s3, [45, 16, 6, 12, 14, 14, 24, 12, 10])

    # szczegóły składników (przejrzystość obliczeń)
    s4 = wb.create_sheet("Szczegóły obliczeń")
    _header(s4, ["Sekcja", "Pozycja", "Rodzaj", "Składnik", "Ilość", "J.m.", "Cena/stawka", "Koszt", "Rbh",
                 "Współczynnik", "Sposób obliczenia"])
    kinds = {"material": "Materiał", "labor": "Robocizna", "equipment": "Sprzęt", "other": "Inne"}
    for s in calc["sections"]:
        for it in s["items"]:
            for l in it["lines"]:
                xlsx_append(s4, [s["name"], it["name"], kinds.get(l["kind"], l["kind"]), l["name"], _n(l["quantity"]),
                           UNIT_PL.get(l["unit"], l["unit"]) if l["kind"] == "other" else l["unit"], _n(l["unit_cost"]), _n(l["cost"]), _n(l["hours"]), _n(l["factor"]),
                           _clean_expl(l["explanation"])])
    _widths(s4, [26, 36, 11, 36, 10, 6, 12, 12, 9, 12, 70])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
