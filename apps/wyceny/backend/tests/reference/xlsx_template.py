"""Szablon XLSX kosztorysu referencyjnego i konwersja wypełnionego pliku do JSON.

    python -m tests.reference.xlsx_template make PLIK.xlsx [--example]   # pusty szablon / przykład syntetyczny
    python -m tests.reference.xlsx_template convert PLIK.xlsx [--status real]  # -> tests/reference/cases/<ID>.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

from .case import CASES, CaseError, validate

ASSUMPTIONS = [
    ("ID", "id", "Krótki identyfikator, np. K01"),
    ("Nazwa / źródło kosztorysu", "source", "np. Dom 120 m² Kowalski, oferta z 03.2026"),
    ("Kto i kiedy liczył ręcznie", "author", "np. Karol, 2026-12-10"),
    ("Stawka VAT [%]", "vat_rate", "8 lub 23 (jedna stawka dla kosztorysu – VAT per pozycja dopiero w etapie 5)"),
    ("Metoda", "method", "szczegółowa albo ryczałt"),
    ("Kwota ryczałtu netto", "lump_sum_net", "tylko dla metody ryczałt"),
    ("Założenia", "assumptions", "Co przyjęto: zakres, ceny z dnia, odpady, stawki, zaokrąglenia, czego nie liczono"),
    ("Obliczenie ręczne", "hand_calculation", "Opis kolejnych kroków albo nazwa dołączonego pliku z obliczeniem"),
    ("Tolerancja [zł]", "tolerance", "Dopuszczalna różnica, domyślnie 0,00"),
]
SURCHARGE_COLS = ["Kod", "Nazwa", "Procent [%]", "Podstawa (np. M albo R+S+KP)", "Rodzaj (koszt / zysk)"]
ITEM_COLS = ["Sekcja", "Pozycja", "J.m.", "Ilość", "Cena stała jedn. netto (opcjonalnie)", "Składnik: rodzaj (M/R/S/T/D)",
             "Składnik: nazwa", "Składnik: j.m.", "Ilość na jednostkę pozycji", "Odpad [%]",
             "Cena jedn. / stawka [zł/h]", "Norma [h na jednostkę] (tylko R)"]
RESULTS = [("Materiały (M)", "M"), ("Robocizna (R)", "R"), ("Sprzęt (S)", "S"), ("Transport (T)", "T"),
           ("Koszty dodatkowe (D)", "D"), ("Koszty bezpośrednie (M+R+S+T+D)", "direct_cost"),
           ("Wartość netto", "net"), ("VAT", "vat"), ("Wartość brutto", "gross"), ("Roboczogodziny", "labor_hours")]
HEAD = Font(bold=True)
FILL = PatternFill("solid", fgColor="DDEBF7")

EXAMPLE = {
    "id": "S01", "source": "PRZYKŁAD SYNTETYCZNY – nie jest kosztorysem firmy", "author": "przykład techniczny",
    "vat_rate": "23", "method": "szczegółowa", "lump_sum_net": "",
    "assumptions": "1 pozycja, 10 szt. Materiał 2 szt./jedn. po 5,00 zł, odpad 10%. Robocizna 0,5 h/jedn. po 80 zł/h.",
    "hand_calculation": "M = 10×2×1,10×5,00 = 110,00; R = 10×0,5×80,00 = 400,00; narzuty 22,00 + 140,00; netto 672,00; "
                        "VAT 154,56; brutto 826,56; 5 h", "tolerance": "0,00",
    "surcharges": [["NM", "Narzut na materiały", 20, "M", "zysk"], ["NR", "Narzut na robociznę", 35, "R", "zysk"]],
    "items": [["Instalacja", "Gniazdo podwójne", "szt", 10, None, "M", "Materiał przykładowy", "szt", 2, 10, 5, None],
              [None, None, None, None, None, "R", "Montaż", "szt", 1, None, 80, 0.5]],
    "results": {"M": 110, "R": 400, "S": 0, "T": 0, "D": 0, "direct_cost": 510, "net": 672, "vat": 154.56,
                "gross": 826.56, "labor_hours": 5},
}


def _header(ws, cols, widths):
    ws.append(cols)
    for i, c in enumerate(ws[1], start=1):
        c.font, c.fill = HEAD, FILL
        c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.column_dimensions[c.column_letter].width = widths[i - 1] if i <= len(widths) else 18


def make(path: Path, example: bool = False, data: dict | None = None) -> None:
    """Pusty szablon, przykład S01 (example=True) albo szablon wypełniony podanymi danymi (data, jak EXAMPLE)."""
    ex = data if data is not None else (EXAMPLE if example else None)
    wb = Workbook()
    ws = wb.active
    ws.title = "Instrukcja"
    for line in [
        "Kosztorys referencyjny do testu porównawczego programu (D-14).",
        "Wypełnij arkusze: Założenia, Narzuty, Pozycje, Wynik ręczny. Arkusz Porównanie wypełnia program.",
        "Wpisuj dane prawdziwe i wynik policzony ręcznie (arkusz, kalkulator). Nie przepisuj wyniku z programu.",
        "Pozycje: jeden wiersz = jeden składnik. Kolejne składniki tej samej pozycji: zostaw puste kolumny A–E.",
        "Rodzaje składników: M materiał, R robocizna (podaj normę h i stawkę zł/h), S sprzęt, T transport, D koszty dodatkowe.",
        "Narzuty liczone kolejno; podstawa to składniki (M, R, S, T, D) i/lub kody wcześniejszych narzutów, np. R+S+KP.",
        "Rabat wpisz jako narzut z ujemnym procentem.",
        "Ceny netto w PLN. Liczby z przecinkiem lub kropką.",
    ] + (["", "TEN PLIK TO PRZYKŁAD SYNTETYCZNY Z FIKCYJNYMI CENAMI – NIE JEST KOSZTORYSEM FIRMY."] if ex else []):
        ws.append([line])
    ws.column_dimensions["A"].width = 120

    ws = wb.create_sheet("Założenia")
    _header(ws, ["Pole", "Wartość", "Opis"], [32, 50, 70])
    for label, key, hint in ASSUMPTIONS:
        ws.append([label, ex.get(key, "") if ex else "", hint])

    ws = wb.create_sheet("Narzuty")
    _header(ws, SURCHARGE_COLS, [10, 32, 12, 30, 20])
    for row in (ex["surcharges"] if ex else []):
        ws.append(row)

    ws = wb.create_sheet("Pozycje")
    _header(ws, ITEM_COLS, [18, 32, 8, 10, 16, 14, 30, 10, 14, 10, 16, 16])
    for row in (ex["items"] if ex else []):
        ws.append(row)
    ws.freeze_panes = "A2"

    ws = wb.create_sheet("Wynik ręczny")
    _header(ws, ["Wartość", "Kwota policzona ręcznie"], [40, 24])
    for label, key in RESULTS:
        ws.append([label, ex["results"][key] if ex else None])

    ws = wb.create_sheet("Porównanie")
    _header(ws, ["Wartość", "Oczekiwany (ręcznie)", "Aplikacja", "Różnica"], [40, 22, 22, 16])
    ws.append(["Wypełnia program po wczytaniu pliku (python -m tests.reference.case)."])
    wb.save(path)


def _s(v) -> str:
    return "" if v is None else str(v).strip()


def convert(path: Path, status: str = "real") -> dict:
    wb = load_workbook(path, data_only=True)
    a = {}
    for row in wb["Założenia"].iter_rows(min_row=2, values_only=True):
        for label, key, _ in ASSUMPTIONS:
            if _s(row[0]) == label:
                a[key] = _s(row[1])
    method = "lump_sum" if a.get("method", "").lower().startswith("rycz") else "detailed"
    surcharges = []
    for r in wb["Narzuty"].iter_rows(min_row=2, values_only=True):
        if not _s(r[0]):
            continue
        surcharges.append({"code": _s(r[0]).upper(), "name": _s(r[1]) or _s(r[0]), "pct": _s(r[2]).replace(",", "."),
                           "base": [b.strip().upper() for b in _s(r[3]).replace(",", "+").split("+") if b.strip()],
                           "kind": "cost" if _s(r[4]).lower().startswith("kos") else "profit"})
    sections: list[dict] = []
    item = None
    for n, r in enumerate(wb["Pozycje"].iter_rows(min_row=2, values_only=True), start=2):
        if not any(_s(v) for v in r):
            continue
        sec, name = _s(r[0]), _s(r[1])
        if name:
            if sec or not sections:
                if not sec:
                    raise CaseError(f"Pozycje, wiersz {n}: pierwsza pozycja musi mieć sekcję")
                if not sections or sections[-1]["name"] != sec:
                    sections.append({"name": sec, "items": []})
            item = {"name": name, "unit": _s(r[2]), "quantity": _s(r[3]), "fixed_unit_price": _s(r[4]) or None,
                    "components": []}
            sections[-1]["items"].append(item)
        if item is None:
            raise CaseError(f"Pozycje, wiersz {n}: składnik bez pozycji")
        if _s(r[5]):
            item["components"].append({"kind": _s(r[5]).upper(), "name": _s(r[6]), "unit": _s(r[7]),
                                       "qty_per_unit": _s(r[8]) or "1", "waste_pct": _s(r[9]) or "0",
                                       "unit_cost": _s(r[10]) or "0", "norm_hours": _s(r[11]) or "0"})
    expected = {}
    for r in wb["Wynik ręczny"].iter_rows(min_row=2, values_only=True):
        for label, key in RESULTS:
            if _s(r[0]) == label and _s(r[1]):
                expected[key] = _s(r[1]).replace(",", ".")
    case = {"id": a.get("id", ""), "status": status,
            "source": a.get("source", "") + (f" ({a['author']})" if a.get("author") else ""),
            "assumptions": a.get("assumptions", ""), "hand_calculation": a.get("hand_calculation", ""),
            "project": {"vat_rate": a.get("vat_rate", "23").replace(",", "."), "method": method,
                        "lump_sum_net": (a.get("lump_sum_net") or "").replace(",", ".") or None},
            "surcharges": surcharges, "sections": sections, "expected": expected,
            "tolerance": (a.get("tolerance") or "0.00").replace(",", ".")}
    validate(case)
    return case


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    m.add_argument("file", type=Path)
    m.add_argument("--example", action="store_true")
    c = sub.add_parser("convert")
    c.add_argument("file", type=Path)
    c.add_argument("--status", default="real", choices=["real", "synthetic"])
    c.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "make":
        make(a.file, a.example)
        print(f"Zapisano {a.file}")
    else:
        case = convert(a.file, a.status)
        out = a.out or CASES / f"{case['id']}.json"
        out.write_text(json.dumps(case, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"Zapisano {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
