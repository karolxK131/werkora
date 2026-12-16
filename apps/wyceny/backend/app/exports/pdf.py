"""Generator oferty PDF (reportlab). Dane wyłącznie z zapisanej wersji projektu i wyniku silnika.

Zasada: klient nie widzi kosztów zakupu, stawek, marży ani zysku, chyba że
użytkownik świadomie włączy `reveal_breakdown`.
"""

from __future__ import annotations

import io
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from xml.sax.saxutils import escape

FONT_DIR = Path(__file__).parent / "fonts"
pdfmetrics.registerFont(TTFont("DejaVu", str(FONT_DIR / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(FONT_DIR / "DejaVuSans-Bold.ttf")))
pdfmetrics.registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold")

LABELS = {
    "pl": {
        "offer": "OFERTA", "no": "Nr oferty", "date": "Data wystawienia", "valid": "Ważna do",
        "client": "Zamawiający", "contractor": "Wykonawca", "investment": "Inwestycja", "address": "Adres",
        "scope": "Zakres prac", "summary": "Zestawienie kosztów", "lp": "Lp.", "item": "Pozycja",
        "qty": "Ilość", "unit": "J.m.", "unit_price": "Cena jedn. netto", "value": "Wartość netto",
        "section": "Sekcja", "net": "Cena netto", "vat": "VAT", "gross": "Cena brutto", "total": "RAZEM",
        "execution": "Termin realizacji", "payment": "Warunki płatności", "warranty": "Gwarancja",
        "exclusions": "Wyłączenia z zakresu prac", "notes": "Uwagi", "signature": "Podpis",
        "variants": "Warianty cenowe", "variant": "Wariant", "tax_id": "NIP", "page": "Strona",
        "breakdown": "Struktura kosztów (ujawniona na życzenie)", "materials": "Materiały",
        "labor": "Robocizna", "equipment": "Sprzęt", "transport": "Transport", "other": "Koszty dodatkowe",
        "overhead": "Narzuty", "currency": "Waluta",
        "fixed_price": "Pozycje z ręczną ceną (cena minus koszt)", "rounding": "Zaokrąglenia i korekty",
        "bank": "Rachunek bankowy",
    },
    "de": {
        "offer": "ANGEBOT", "no": "Angebotsnr.", "date": "Datum", "valid": "Gültig bis",
        "client": "Auftraggeber", "contractor": "Auftragnehmer", "investment": "Bauvorhaben", "address": "Adresse",
        "scope": "Leistungsumfang", "summary": "Kostenübersicht", "lp": "Pos.", "item": "Leistung",
        "qty": "Menge", "unit": "Einh.", "unit_price": "EP netto", "value": "GP netto",
        "section": "Titel", "net": "Nettobetrag", "vat": "MwSt.", "gross": "Bruttobetrag", "total": "SUMME",
        "execution": "Ausführungszeitraum", "payment": "Zahlungsbedingungen", "warranty": "Gewährleistung",
        "exclusions": "Nicht im Leistungsumfang enthalten", "notes": "Anmerkungen", "signature": "Unterschrift",
        "variants": "Preisvarianten", "variant": "Variante", "tax_id": "USt-IdNr.", "page": "Seite",
        "breakdown": "Kostenstruktur (auf Wunsch offengelegt)", "materials": "Material",
        "labor": "Lohn", "equipment": "Geräte", "transport": "Transport", "other": "Sonstige Kosten",
        "overhead": "Zuschläge", "currency": "Währung",
        "fixed_price": "Festpreis-Positionen (Preis abzgl. Kosten)", "rounding": "Rundung und Korrekturen",
        "bank": "Bankverbindung",
    },
}


def fmt(v: Any, lang: str = "pl", decimals: int = 2) -> str:
    d = Decimal(str(v or 0)).quantize(Decimal(1).scaleb(-decimals))
    s = f"{d:,.{decimals}f}"
    return s.replace(",", " ").replace(".", ",") if lang == "pl" else s.replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_qty(v: Any, lang: str) -> str:
    d = Decimal(str(v)).normalize()
    if d == d.to_integral():
        return fmt(d, lang, 0)
    return fmt(d, lang, min(4, max(2, -d.as_tuple().exponent)))  # 123,4567 nie jest zaokrąglane do 123,46


_GLYPHS: set[int] | None = None


def _printable(text: str) -> str:
    """Usuwa znaki, których czcionka PDF nie ma (emoji itp. – inaczej wychodzą kwadraty)."""
    global _GLYPHS
    if _GLYPHS is None:
        _GLYPHS = set(pdfmetrics.getFont("DejaVu").face.charToGlyph)
    return "".join(ch for ch in text if ch in "\n\t" or ord(ch) in _GLYPHS).strip()


def _p(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(_printable(text or "")).replace("\n", "<br/>"), style)


def build_offer_pdf(*, company: dict, logo: bytes | None, offer: dict, data: dict, calc: dict,
                    kind: str = "detailed", reveal_breakdown: bool = False,
                    variants: list[dict] | None = None, notice: str | None = None) -> bytes:
    p = data["project"]
    lang = offer.get("language") or p.get("offer_language") or "pl"
    L = LABELS.get(lang, LABELS["pl"])
    cur = p["currency"]
    color = colors.HexColor(company.get("offer_color") or "#1f4e79")

    base = ParagraphStyle("b", fontName="DejaVu", fontSize=9, leading=12)
    small = ParagraphStyle("s", parent=base, fontSize=7.5, leading=9.5, textColor=colors.HexColor("#555555"))
    h1 = ParagraphStyle("h1", parent=base, fontName="DejaVu-Bold", fontSize=18, leading=22, textColor=color)
    h2 = ParagraphStyle("h2", parent=base, fontName="DejaVu-Bold", fontSize=11, leading=14, textColor=color,
                        spaceBefore=8, spaceAfter=4)
    bold = ParagraphStyle("bd", parent=base, fontName="DejaVu-Bold")
    right = ParagraphStyle("r", parent=base, alignment=TA_RIGHT)
    right_b = ParagraphStyle("rb", parent=bold, alignment=TA_RIGHT)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm,
                            bottomMargin=16 * mm, title=f"{L['offer']} {offer['number']}",
                            author=company.get("name") or "")
    W = A4[0] - 32 * mm
    story: list = []

    # nagłówek: logo + dane firmy
    left: list = []
    if logo:
        try:
            ir = ImageReader(io.BytesIO(logo))
            iw, ih = ir.getSize()
            h = 18 * mm
            left.append(Image(io.BytesIO(logo), width=h * iw / ih, height=h))
        except Exception:  # noqa: BLE001 – uszkodzone logo nie blokuje oferty
            pass
    comp_lines = [company.get("name") or "", company.get("address") or ""]
    if company.get("tax_id"):
        comp_lines.append(f"{L['tax_id']}: {company['tax_id']}")
    if company.get("bank_account"):
        comp_lines.append(f"{L['bank']}: {company['bank_account']}")
    comp_lines += [x for x in (company.get("phone"), company.get("email"), company.get("website")) if x]
    head = Table([[left or "", [_p(comp_lines[0], bold), _p("\n".join(comp_lines[1:]), small)]]],
                 colWidths=[W * 0.45, W * 0.55])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 0), (1, 0), "RIGHT")]))
    story += [head, Spacer(1, 6 * mm)]

    story.append(_p(f"{L['offer']} {offer['number']}", h1))
    meta = [[L["date"], offer["issued"], L["valid"], offer.get("valid_until") or "—"]]
    t = Table(meta, colWidths=[W * 0.2, W * 0.3, W * 0.2, W * 0.3])
    t.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "DejaVu", 9), ("TEXTCOLOR", (0, 0), (0, 0), color),
                           ("TEXTCOLOR", (2, 0), (2, 0), color)]))
    story += [t, Spacer(1, 4 * mm)]

    cl = p.get("client") or {}
    client_txt = "\n".join(x for x in [cl.get("name"), cl.get("contact_person"), cl.get("address"),
                                         (f"{L['tax_id']}: {cl['tax_id']}" if cl.get("tax_id") else ""),
                                         cl.get("phone"), cl.get("email")] if x)
    inv_txt = "\n".join(x for x in [p.get("name"), p.get("investment_address"), p.get("object_type"),
                                      (f"{fmt(p['area_m2'], lang, 0)} m²" if p.get("area_m2") else "")] if x)
    parties = Table([[_p(L["client"], h2), _p(L["investment"], h2)], [_p(client_txt, base), _p(inv_txt, base)]],
                    colWidths=[W / 2, W / 2])
    parties.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story += [parties, Spacer(1, 2 * mm)]

    if p.get("scope_description"):
        story += [_p(L["scope"], h2), _p(p["scope_description"], base)]

    # zestawienie
    story.append(_p(L["summary"], h2))
    head_style = [
        ("FONT", (0, 0), (-1, 0), "DejaVu-Bold", 8.5),
        ("FONT", (0, 1), (-1, -1), "DejaVu", 8.5),
        ("BACKGROUND", (0, 0), (-1, 0), color),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 1), (-1, -1), 0.25, colors.HexColor("#d0d7de")),
    ]
    hdr = ParagraphStyle("hdr", parent=bold, fontSize=8.5, leading=10, textColor=colors.white)
    hdr_r = ParagraphStyle("hdr_r", parent=hdr, alignment=TA_RIGHT)
    # ryczałt: ceny pozycji nie sumują się do ceny końcowej, więc ich nie pokazujemy
    lump = Decimal(calc.get("lump_sum_adjustment") or 0) != 0

    def money_cell(v):
        return _p("—" if lump else fmt(v, lang), right)

    # numeracja sekcji jak na ekranie i w XLSX (puste sekcje pomijamy, ale nie przesuwamy numerów)
    sections = [(i, s) for i, s in enumerate(calc["sections"], 1) if s["items"]]
    if kind == "detailed":
        rows = [[_p(L["lp"], hdr), _p(L["item"], hdr), _p(L["qty"], hdr_r), _p(L["unit"], hdr),
                 _p(f"{L['unit_price']} [{cur}]", hdr_r), _p(f"{L['value']} [{cur}]", hdr_r)]]
        style = list(head_style)
        for si, s in sections:
            rows.append([f"{si}", _p(s["name"], bold), "", "", "", _p("" if lump else fmt(s["value"], lang), right_b)])
            style.append(("BACKGROUND", (0, len(rows) - 1), (-1, len(rows) - 1), colors.HexColor("#eef2f6")))
            for ii, it in enumerate(s["items"], 1):
                if Decimal(str(it["quantity"])) == 0:
                    continue  # pozycja z ilością 0 nie jest drukowana (numeracja zostaje jak na ekranie)
                name = it["name"]
                rows.append([f"{si}.{ii}", _p(name, base), _p(fmt_qty(it["quantity"], lang), right), it["unit"],
                             money_cell(it["unit_price"]), money_cell(it["value"])])
        t = Table(rows, colWidths=[W * 0.07, W * 0.45, W * 0.1, W * 0.07, W * 0.15, W * 0.16], repeatRows=1)
        t.setStyle(TableStyle(style))
    else:
        rows = [[_p(L["lp"], hdr), _p(L["section"], hdr), _p(f"{L['value']} [{cur}]", hdr_r)]]
        for si, s in sections:
            rows.append([f"{si}", _p(s["name"], base), money_cell(s["value"])])
        t = Table(rows, colWidths=[W * 0.08, W * 0.67, W * 0.25], repeatRows=1)
        t.setStyle(TableStyle(head_style))
    story += [t, Spacer(1, 3 * mm)]

    totals = Table([
        [L["net"], f"{fmt(calc['net'], lang)} {cur}"],
        [f"{L['vat']} {fmt(calc['vat_rate'], lang, 0)}%", f"{fmt(calc['vat'], lang)} {cur}"],
        [L["gross"], f"{fmt(calc['gross'], lang)} {cur}"],
    ], colWidths=[W * 0.25, W * 0.25], hAlign="RIGHT")
    totals.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), "DejaVu", 10), ("FONT", (0, 2), (-1, 2), "DejaVu-Bold", 11),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"), ("LINEABOVE", (0, 2), (-1, 2), 1, color),
        ("TEXTCOLOR", (0, 2), (-1, 2), color),
    ]))
    story += [KeepTogether([totals]), Spacer(1, 4 * mm)]

    if variants:
        vrows = [[_p(L["variant"], hdr), _p(f"{L['net']} [{cur}]", hdr_r), _p(f"{L['gross']} [{cur}]", hdr_r)]]
        for v in variants:
            vrows.append([_p(v["variant_name"] or v["name"], base), _p(fmt(v["net"], lang), right),
                          _p(fmt(v["gross"], lang), right)])
        vt = Table(vrows, colWidths=[W * 0.5, W * 0.25, W * 0.25])
        vt.setStyle(TableStyle(head_style))
        story += [_p(L["variants"], h2), vt]

    if reveal_breakdown:
        c = calc["costs"]
        sur = sum(Decimal(s["amount"]) for s in calc["surcharges"])
        br = [[L["materials"], fmt(c["M"], lang)], [L["labor"], fmt(c["R"], lang)],
              [L["equipment"], fmt(c["S"], lang)], [L["transport"], fmt(c["T"], lang)],
              [L["other"], fmt(c["D"], lang)], [L["overhead"], fmt(sur, lang)]]
        # pozycje z ręczną ceną i zaokrąglenia – żeby pozycje rozbicia sumowały się do ceny netto
        fixed = Decimal(calc.get("fixed_adjustment") or 0)
        if fixed != 0:
            br.append([L["fixed_price"], fmt(fixed, lang)])
        rd = Decimal(calc.get("rounding_diff") or 0) + Decimal(calc.get("lump_sum_adjustment") or 0)
        if rd != 0:
            br.append([L["rounding"], fmt(rd, lang)])
        br.append([L["net"], fmt(calc["net"], lang)])
        bt = Table(br, colWidths=[W * 0.3, W * 0.2])
        bt.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "DejaVu", 9), ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                                ("FONT", (0, len(br) - 1), (-1, len(br) - 1), "DejaVu-Bold", 9),
                                ("LINEABOVE", (0, len(br) - 1), (-1, len(br) - 1), 0.5, colors.HexColor("#999999"))]))
        story += [_p(L["breakdown"], h2), bt]

    def block(title: str, text: str | None):
        if text:
            story.extend([_p(title, h2), _p(text, base)])

    block(L["execution"], p.get("execution_time"))
    block(L["payment"], p.get("payment_terms") or company.get("payment_terms"))
    block(L["warranty"], p.get("warranty_terms") or company.get("warranty_terms"))
    block(L["exclusions"], p.get("exclusions") or company.get("exclusions"))
    block(L["notes"], p.get("offer_notes"))

    story.append(Spacer(1, 14 * mm))
    sig = Table([["", "................................................"],
                 ["", company.get("signature_name") or L["signature"]]], colWidths=[W * 0.55, W * 0.45])
    sig.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "DejaVu", 9), ("ALIGN", (1, 0), (1, -1), "CENTER")]))
    story.append(KeepTogether([sig]))

    footer = company.get("offer_footer") or ""

    def on_page(canvas, doc_):
        canvas.saveState()
        canvas.setFont("DejaVu", 7)
        canvas.setFillColor(colors.HexColor("#777777"))
        # długa stopka zawija się w lewej części strony (do 3 linii) i nie nachodzi na numer oferty/strony
        fp = Paragraph(escape(_printable(footer[:200])), ParagraphStyle(
            "ft", fontName="DejaVu", fontSize=7, leading=8.5, textColor=colors.HexColor("#777777")))
        _w, fh = fp.wrapOn(canvas, W * 0.6, 12 * mm)
        fp.drawOn(canvas, 16 * mm, 14 * mm - fh)
        canvas.drawRightString(A4[0] - 16 * mm, 9 * mm, f"{offer['number']} · {L['page']} {doc_.page}")
        if notice:  # np. oferta odtworzona po aktualizacji (H-4) – na każdej stronie, nie do usunięcia z wydruku
            canvas.setFillColor(colors.HexColor("#b00020"))
            canvas.drawString(16 * mm, 5 * mm, notice[:160])
        canvas.restoreState()

    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    return buf.getvalue()


def today() -> str:
    return date.today().isoformat()
