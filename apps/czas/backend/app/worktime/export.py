"""Eksport miesięcznej ewidencji: PDF (dokument do akt) i XLSX (kadry, księgowość).

Dane wyłącznie z zapisanej migawki `monthly_time_records` – dokument nie zmienia się po korektach kart,
dopóki ewidencja nie zostanie wygenerowana ponownie. Bez stawek i kwot (D-06).
"""

from __future__ import annotations

import io
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

FONT_DIR = Path(__file__).resolve().parent.parent / "core" / "fonts"
pdfmetrics.registerFont(TTFont("DejaVu", str(FONT_DIR / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(FONT_DIR / "DejaVuSans-Bold.ttf")))
pdfmetrics.registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold")

MONTHS = ("styczeń", "luty", "marzec", "kwiecień", "maj", "czerwiec", "lipiec", "sierpień", "wrzesień",
          "październik", "listopad", "grudzień")
CONTRACTS = {"UOP": "umowa o pracę", "UZ": "umowa zlecenie", "UOD": "umowa o dzieło", "B2B": "B2B"}
SYSTEMS = {"podstawowy": "podstawowy", "rownowazny": "równoważny", "zadaniowy": "zadaniowy",
           "ruchomy": "ruchomy", "brak": "–"}
STATUS = {"generated": "wygenerowana – do potwierdzenia", "confirmed": "potwierdzona",
          "superseded": "nieaktualna (miesiąc odblokowano)"}
DAY_COLUMNS = ("Data", "Dzień", "Rodzaj", "Od", "Do", "Godz.", "Noc", "Nadg.", "Nieobecność", "Wymiar nieob.")


def hm(minutes: int | None) -> str:
    if minutes is None:
        return "–"
    h, m = divmod(int(minutes), 60)
    return f"{h}:{m:02d}"


def month_label(rec: dict) -> str:
    m = rec["period_month"]
    return f"{MONTHS[m.month - 1]} {m.year}"


def _contract(rec: dict) -> str:
    out = CONTRACTS.get(rec["contract_type"], rec["contract_type"])
    if rec["contract_type"] == "UOP":
        out += f", system {SYSTEMS.get(rec['working_time_system'] or 'podstawowy', '–')}"
        if rec.get("fte") is not None:
            out += f", etat {rec['fte']:g}"
    return out


def summary_rows(rec: dict) -> list[tuple[str, str]]:
    t = rec["totals"]
    uop = rec["contract_type"] == "UOP"
    rows = [("Przepracowane godziny", hm(rec["worked_minutes"])), ("Dni pracy", str(t.get("work_days", 0)))]
    if uop:
        rows[0:0] = [("Wymiar czasu pracy", hm(rec["norm_minutes"])),
                     ("Wymiar po odliczeniu nieobecności", hm(t.get("norm_after_absences_minutes")))]
        rows += [("Godziny w porze nocnej", hm(rec["night_minutes"])),
                 ("Praca w niedziele", hm(rec["sunday_minutes"])),
                 ("Praca w święta", hm(rec["holiday_minutes"])),
                 ("Nadgodziny dobowe", hm(rec["overtime_daily_minutes"])),
                 ("Nadgodziny z przekroczenia przeciętnej tygodniowej",
                  hm(rec["overtime_weekly_minutes"]) if t.get("period_end") else "na koniec okresu rozliczeniowego"),
                 ("Nadgodziny z dodatkiem 50%", hm(rec["overtime_50_minutes"])),
                 ("Nadgodziny z dodatkiem 100%", hm(rec["overtime_100_minutes"]))]
        if t.get("over_fte_minutes"):
            rows.append(("Godziny ponad wymiar etatu (limit z umowy)", hm(t["over_fte_minutes"])))
    for a in t.get("absences", []):
        kind = "" if a["excused"] else " (nieusprawiedliwiona)"
        rows.append((f"{a['label']}{kind}", f"{a['days']} dni, {hm(a['minutes'])}"))
    return rows


def _day_row(d: dict) -> list[str]:
    dd = date.fromisoformat(d["date"])
    kind = d["kind"]
    if d.get("holiday"):
        kind = f"święto – {d['holiday']}" if kind == "święto" else f"{kind} (święto: {d['holiday']})"
    return [dd.strftime("%d.%m"), d["weekday"], kind, d["start"] or "", d["end"] or "",
            hm(d["worked"]) if d["worked"] else "", hm(d["night"]) if d["night"] else "",
            hm(d["overtime"]) if d["overtime"] else "", d["absence"] or "",
            hm(d["absence_minutes"]) if d["absence_minutes"] else ""]


# ---------------- PDF ----------------


def pdf(rec: dict, company: str) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm,
                            topMargin=10 * mm, bottomMargin=12 * mm,
                            title=f"Ewidencja czasu pracy – {rec['employee_name']} – {month_label(rec)}")
    base = ParagraphStyle("b", fontName="DejaVu", fontSize=8.5, leading=11)
    h1 = ParagraphStyle("h1", parent=base, fontName="DejaVu-Bold", fontSize=13, leading=16)
    small = ParagraphStyle("s", parent=base, fontSize=7.5, leading=9.5, textColor=colors.HexColor("#555555"))
    story = [Paragraph(f"Ewidencja czasu pracy – {escape(month_label(rec))}", h1), Spacer(1, 2 * mm),
             Paragraph(f"<b>Pracodawca:</b> {escape(company)} &nbsp;&nbsp; <b>Pracownik:</b> "
                       f"{escape(rec['employee_name'])} &nbsp;&nbsp; <b>Forma:</b> {escape(_contract(rec))}", base)]
    t = rec["totals"]
    if rec["contract_type"] == "UOP":
        story.append(Paragraph(f"Okres rozliczeniowy od {t['period_start']}"
                               + (f" do {t['period_end']}" if t.get("period_end") else " (trwa)"), base))
    story.append(Spacer(1, 3 * mm))

    data = [list(DAY_COLUMNS)] + [_day_row(d) for d in rec["days"]]
    widths = [14 * mm, 11 * mm, 70 * mm, 14 * mm, 14 * mm, 15 * mm, 14 * mm, 14 * mm, 72 * mm, 25 * mm]
    table = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    style = [("FONT", (0, 0), (-1, -1), "DejaVu", 7.5), ("FONT", (0, 0), (-1, 0), "DejaVu-Bold", 7.5),
             ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#bbbbbb")),
             ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eeeeee")),
             ("ALIGN", (3, 1), (7, -1), "RIGHT"), ("ALIGN", (9, 1), (9, -1), "RIGHT"),
             ("TOPPADDING", (0, 0), (-1, -1), 1.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.2)]
    for i, d in enumerate(rec["days"], start=1):
        if d.get("sunday") or d.get("holiday"):
            style.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#f6f6f6")))
    table.setStyle(TableStyle(style))
    story += [table, Spacer(1, 4 * mm)]

    summary = Table([[a, b] for a, b in summary_rows(rec)], colWidths=[90 * mm, 50 * mm], hAlign="LEFT")
    summary.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "DejaVu", 8), ("FONT", (1, 0), (1, -1), "DejaVu-Bold", 8),
                                 ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#dddddd")),
                                 ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5)]))
    block = [Paragraph("<b>Podsumowanie miesiąca</b>", base), Spacer(1, 1.5 * mm), summary]
    if rec["warnings"]:
        block += [Spacer(1, 3 * mm), Paragraph("<b>Uwagi</b>", base)]
        block += [Paragraph("• " + escape(w["message"]), base) for w in rec["warnings"]]
    story.append(KeepTogether(block))
    confirmed = (f"Potwierdzona {rec['confirmed_at']:%d.%m.%Y} przez {escape(rec['confirmed_by'] or '–')}"
                 if rec.get("confirmed_at") else escape(STATUS.get(rec["status"], rec["status"])))
    story += [Spacer(1, 8 * mm),
              Table([["", ""], ["Podpis pracodawcy", "Podpis pracownika (zapoznałem się)"]],
                    colWidths=[90 * mm, 90 * mm], hAlign="LEFT", style=TableStyle([
                        ("FONT", (0, 0), (-1, -1), "DejaVu", 7.5), ("LINEABOVE", (0, 1), (0, 1), 0.5, colors.black),
                        ("LINEABOVE", (1, 1), (1, 1), 0.5, colors.black), ("TOPPADDING", (0, 0), (-1, 0), 10)])),
              Spacer(1, 4 * mm),
              Paragraph(f"Status: {confirmed}. Rewizja {rec['revision']}, wygenerowana "
                        f"{rec['generated_at']:%d.%m.%Y %H:%M}, reguły {escape(rec['rules_version'])}. "
                        "Dokument z zatwierdzonych kart czasu pracy i wniosków urlopowych.", small)]
    doc.build(story)
    return buf.getvalue()


# ---------------- XLSX ----------------

BOLD = Font(bold=True)
HEAD = PatternFill("solid", fgColor="EEEEEE")


def _autosize(ws, widths: list[int]) -> None:
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


def xlsx(rec: dict, company: str) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Ewidencja"
    ws.append([f"Ewidencja czasu pracy – {month_label(rec)}"])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append(["Pracodawca", company])
    ws.append(["Pracownik", rec["employee_name"]])
    ws.append(["Forma", _contract(rec)])
    ws.append(["Status", STATUS.get(rec["status"], rec["status"])])
    ws.append([])
    ws.append(list(DAY_COLUMNS))
    for c in ws[ws.max_row]:
        c.font, c.fill = BOLD, HEAD
    for d in rec["days"]:
        ws.append(_day_row(d))
    ws.append([])
    ws.append(["Podsumowanie"])
    ws.cell(ws.max_row, 1).font = BOLD
    for a, b in summary_rows(rec):
        ws.append([a, b])
    if rec["warnings"]:
        ws.append([])
        ws.append(["Uwagi"])
        ws.cell(ws.max_row, 1).font = BOLD
        for w in rec["warnings"]:
            ws.append([w["message"]])
    for row in ws.iter_rows():
        for c in row:
            if isinstance(c.value, str):
                c.data_type = "s"  # tekst użytkownika nigdy jako formuła
    _autosize(ws, [14, 8, 34, 8, 8, 9, 9, 9, 34, 12])
    return _save(wb)


MONTH_COLUMNS = ("Pracownik", "Forma", "Wymiar", "Przepracowane", "Noc", "Niedziele", "Święta",
                 "Nadgodziny 50%", "Nadgodziny 100%", "Nadgodziny razem", "Nieobecności", "Uwagi", "Status")


def month_xlsx(items: list[dict], month: str, company: str) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = month
    ws.append([f"Ewidencja czasu pracy – zestawienie {month} – {company}"])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([])
    ws.append(list(MONTH_COLUMNS))
    for c in ws[ws.max_row]:
        c.font, c.fill = BOLD, HEAD
        c.alignment = Alignment(wrap_text=True)
    for r in items:
        ws.append([r["employee_name"], CONTRACTS.get(r["contract_type"], r["contract_type"]), hm(r["norm_minutes"]),
                   hm(r["worked_minutes"]), hm(r["night_minutes"]), hm(r["sunday_minutes"]),
                   hm(r["holiday_minutes"]), hm(r["overtime_50_minutes"]), hm(r["overtime_100_minutes"]),
                   hm(r["overtime_minutes"]), hm(r["absence_minutes"]), r["warnings_count"],
                   STATUS.get(r["status"], r["status"])])
    for row in ws.iter_rows():
        for c in row:
            if isinstance(c.value, str):
                c.data_type = "s"
    _autosize(ws, [28, 16, 10, 13, 9, 10, 9, 13, 14, 14, 13, 8, 28])
    return _save(wb)


def _save(wb: Workbook) -> bytes:
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
