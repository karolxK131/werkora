"""Protokół wykonanych prac dla klienta (PDF do podpisu) z raportów z budowy.

Zawiera tylko ilości materiałów i godziny pracy (z zatwierdzonych kart Czasu pracy) – bez cen zakupu i stawek. Kwotę do zapłaty (opcjonalnie)
wpisuje szef przy tworzeniu protokołu. Na końcu miejsca na podpisy wykonawcy i klienta.
"""

from __future__ import annotations

import io
from datetime import date
from decimal import Decimal

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .pdf import _p, fmt, fmt_qty  # rejestruje też czcionkę DejaVu (polskie znaki)


def _d(v: date) -> str:
    return v.strftime("%d.%m.%Y")


def build_site_protocol_pdf(*, company: dict, logo: bytes | None, project: dict, title: str,
                            period: tuple[date, date], materials: list[dict], labor: list[dict],
                            total_hours: Decimal, diary: list[dict], amount_net: Decimal | None, notes: str,
                            issued: date, labor_note: str | None = None,
                            reported_hours: Decimal | None = None) -> bytes:
    color = colors.HexColor(company.get("offer_color") or "#1f4e79")
    base = ParagraphStyle("b", fontName="DejaVu", fontSize=9, leading=12)
    small = ParagraphStyle("s", parent=base, fontSize=7.5, leading=9.5, textColor=colors.HexColor("#555555"))
    h1 = ParagraphStyle("h1", parent=base, fontName="DejaVu-Bold", fontSize=16, leading=20, textColor=color)
    h2 = ParagraphStyle("h2", parent=base, fontName="DejaVu-Bold", fontSize=11, leading=14, textColor=color,
                        spaceBefore=8, spaceAfter=4)
    bold = ParagraphStyle("bd", parent=base, fontName="DejaVu-Bold")

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm,
                            bottomMargin=16 * mm, title=f"{title} – {project['number']}",
                            author=company.get("name") or "")
    W = A4[0] - 32 * mm
    story: list = []

    left: list = []
    if logo:
        try:
            ir = ImageReader(io.BytesIO(logo))
            iw, ih = ir.getSize()
            h = 16 * mm
            left.append(Image(io.BytesIO(logo), width=h * iw / ih, height=h))
        except Exception:  # noqa: BLE001 – uszkodzone logo nie blokuje protokołu
            pass
    comp = [company.get("name") or "", company.get("address") or ""]
    if company.get("tax_id"):
        comp.append(f"NIP: {company['tax_id']}")
    comp += [x for x in (company.get("phone"), company.get("email")) if x]
    head = Table([[left or "", [_p(comp[0], bold), _p("\n".join(comp[1:]), small)]]], colWidths=[W * 0.45, W * 0.55])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 0), (1, 0), "RIGHT")]))
    story += [head, Spacer(1, 6 * mm), _p(title.upper(), h1)]

    when = _d(period[0]) if period[0] == period[1] else f"{_d(period[0])} – {_d(period[1])}"
    meta = Table([["Zlecenie", f"{project['number']} – {project['name']}"], ["Okres prac", when],
                  ["Data protokołu", _d(issued)]], colWidths=[W * 0.22, W * 0.78])
    meta.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "DejaVu", 9), ("TEXTCOLOR", (0, 0), (0, -1), color)]))
    story += [Spacer(1, 2 * mm), meta, Spacer(1, 3 * mm)]

    cl = project.get("client") or {}
    client_txt = "\n".join(x for x in [cl.get("name"), cl.get("address"),
                                         f"NIP: {cl['tax_id']}" if cl.get("tax_id") else "", cl.get("phone")] if x)
    parties = Table([[_p("Zamawiający", h2), _p("Miejsce prac", h2)],
                     [_p(client_txt or "—", base), _p(project.get("address") or project["name"], base)]],
                    colWidths=[W / 2, W / 2])
    parties.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story.append(parties)

    grid = [("FONT", (0, 0), (-1, -1), "DejaVu", 8.5), ("FONT", (0, 0), (-1, 0), "DejaVu-Bold", 8.5),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f3f5")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#cccccc")), ("ALIGN", (-2, 1), (-1, -1), "RIGHT")]

    if materials:
        story.append(_p("Wbudowane materiały", h2))
        rows = [["Lp.", "Materiał", "Ilość", "J.m."]]
        rows += [[str(i), _p(m["name"], base), fmt_qty(m["quantity"], "pl"), m["unit"]]
                 for i, m in enumerate(materials, 1)]
        t = Table(rows, colWidths=[W * 0.07, W * 0.65, W * 0.15, W * 0.13], repeatRows=1)
        t.setStyle(TableStyle(grid + [("ALIGN", (-1, 0), (-1, -1), "LEFT"), ("ALIGN", (2, 0), (2, -1), "RIGHT"),
                                      ("LEFTPADDING", (-1, 0), (-1, -1), 10)]))
        story.append(t)

    if labor:
        story.append(_p("Czas pracy", h2))
        named = any(x["worker"] for x in labor)
        if named:
            rows = [["Lp.", "Pracownik", "Rodzaj pracy", "Godziny"]]
            rows += [[str(i), _p(x["worker"], base), _p(x["trade"] or "—", base), fmt(x["hours"], "pl", 2)]
                     for i, x in enumerate(labor, 1)]
            widths = [W * 0.07, W * 0.40, W * 0.38, W * 0.15]
        else:
            rows = [["Lp.", "Rodzaj pracy", "", "Godziny"]]
            rows += [[str(i), _p(x["trade"] or "Prace montażowe", base), "", fmt(x["hours"], "pl", 2)]
                     for i, x in enumerate(labor, 1)]
            widths = [W * 0.07, W * 0.63, W * 0.15, W * 0.15]
        rows.append(["", _p("Razem godzin", bold), "", fmt(total_hours, "pl", 2)])
        t = Table(rows, colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle(grid + [("FONT", (-1, -1), (-1, -1), "DejaVu-Bold", 8.5)]))
        story.append(t)

    if not labor and labor_note:  # brak zatwierdzonych kart Czasu pracy – wyjaśnienie zamiast pustej sekcji
        story += [_p("Czas pracy", h2), _p(labor_note, base)]
    if reported_hours:
        story.append(_p(f"Godziny zgłoszone w raportach z budowy: {fmt(reported_hours, 'pl', 2)} h "
                        "(informacyjnie; podstawą rozliczenia czasu pracy są zatwierdzone karty czasu pracy).", small))

    if diary:
        story.append(_p("Uwagi z budowy", h2))
        for e in diary:
            story.append(_p(f"{_d(e['date'])}: {e['note']}", base))

    if amount_net is not None:
        vat_rate = Decimal(str(project.get("vat_rate") or 0))
        vat = (amount_net * vat_rate / 100).quantize(Decimal("0.01"))
        cur = project.get("currency") or "PLN"
        story.append(_p("Wynagrodzenie za wykonane prace", h2))
        t = Table([["Kwota netto", f"{fmt(amount_net)} {cur}"], [f"VAT {fmt(vat_rate, 'pl', 0)}%", f"{fmt(vat)} {cur}"],
                   ["Kwota brutto", f"{fmt(amount_net + vat)} {cur}"]], colWidths=[W * 0.7, W * 0.3])
        t.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "DejaVu", 9), ("FONT", (0, -1), (-1, -1), "DejaVu-Bold", 9),
                               ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                               ("LINEABOVE", (0, -1), (-1, -1), 0.5, colors.HexColor("#999999"))]))
        story.append(t)

    if notes:
        story += [_p("Uwagi", h2), _p(notes, base)]

    story += [Spacer(1, 6 * mm), _p("Zamawiający potwierdza wykonanie powyższych prac i wbudowanie wymienionych "
                                    "materiałów. Uwagi do wykonania zgłasza poniżej lub na odwrocie protokołu.", small),
              Spacer(1, 16 * mm)]
    sig = Table([["................................................", "................................................"],
                 ["Wykonawca (data i podpis)", "Zamawiający (data i podpis)"]], colWidths=[W / 2, W / 2])
    sig.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "DejaVu", 9), ("ALIGN", (0, 0), (-1, -1), "CENTER")]))
    story.append(KeepTogether([sig]))

    def on_page(canvas, doc_):
        canvas.saveState()
        canvas.setFont("DejaVu", 7)
        canvas.setFillColor(colors.HexColor("#777777"))
        canvas.drawString(16 * mm, 9 * mm, (company.get("name") or "")[:120])
        canvas.drawRightString(A4[0] - 16 * mm, 9 * mm, f"{project['number']} · Strona {doc_.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    return buf.getvalue()
