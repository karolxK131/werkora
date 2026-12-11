"""Eksport do płac: miesięczne zestawienie dla biura rachunkowego (po MVP, założenia PL1–PL6).

Źródłem są bieżące miesięczne ewidencje (te same liczby co w PDF/XLSX ewidencji), więc biuro płac
dostaje dokładnie to, co szef / kadry zatwierdzili. Godziny jako liczby dziesiętne (np. 7,5), bo tak
je wpisuje się w programach płacowych. Nieobecności rozbite na rodzaje (dni i godziny).

PL1  Jeden wiersz na pracownika z ewidencją w miesiącu (bez wierszy „superseded”).
PL2  Kolumny nieobecności tworzone z rodzajów, które wystąpiły w miesiącu (urlop wypoczynkowy, L4 …).
PL3  Kolumny wynagrodzenia (składnik podstawowy ważny na koniec miesiąca) tylko dla szefa (D-06).
PL4  Miesiąc niezablokowany lub ewidencje niepotwierdzone → wyraźna uwaga w pliku (eksport możliwy).
PL5  CSV: separator „;”, przecinek dziesiętny, UTF-8 z BOM – otwiera się poprawnie w polskim Excelu.
PL6  Każde pobranie zapisuje się w dzienniku zdarzeń (dane płacowe).
"""

from __future__ import annotations

import csv
import io
from datetime import date
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..core.export_safe import csv_safe_row, xlsx_append
from ..core.permissions import allowed
from ..identity.models import User
from ..pay.models import PayTerms
from . import periods
from .export import CONTRACTS, STATUS
from .records import month_end

PAY_KINDS = {"hourly": "godzinowa", "monthly": "miesięczna", "daily": "dzienna", "lump_sum": "ryczałt"}

BASE_COLUMNS = ("Nr ewid.", "Nazwisko", "Imię", "Forma", "Etat", "Dni pracy", "Norma [h]", "Przepracowane [h]",
                "Nadgodziny 50% [h]", "Nadgodziny 100% [h]", "Noc [h]", "Niedziele [h]", "Święta [h]")
TAIL_COLUMNS = ("Nieobecności razem [h]", "Uwagi w ewidencji", "Status ewidencji")
PAY_COLUMNS = ("Wynagrodzenie zasadnicze", "Rodzaj stawki", "Waluta")


def _h(minutes: int | None) -> float | None:
    return None if minutes is None else round(minutes / 60, 2)


def _base_pay(db: Session, company_id: int, employee_ids: list[int], m: date) -> dict[int, PayTerms]:
    """Składnik podstawowy ważny na koniec miesiąca (albo ostatni ważny w miesiącu)."""
    if not employee_ids:
        return {}
    end = month_end(m)
    rows = db.scalars(select(PayTerms).where(
        PayTerms.company_id == company_id, PayTerms.employee_id.in_(employee_ids), PayTerms.component == "base",
        PayTerms.status == "active", PayTerms.valid_from <= end,
        or_(PayTerms.valid_to.is_(None), PayTerms.valid_to >= m)).order_by(PayTerms.valid_from))
    return {p.employee_id: p for p in rows}   # późniejszy nadpisuje wcześniejszy


def build(db: Session, user: User, m: date) -> dict:
    """Dane zestawienia: nagłówki, wiersze i uwagi (wspólne dla XLSX i CSV)."""
    cid = user.company_id
    recs = periods.current_records(db, cid, m)
    with_pay = allowed(user.role, "pay.view")
    labels = sorted({a["label"] for r, _ in recs for a in (r.totals or {}).get("absences", [])})
    pay = _base_pay(db, cid, [e.id for _, e in recs], m) if with_pay else {}

    columns = list(BASE_COLUMNS)
    for label in labels:
        columns += [f"{label} [dni]", f"{label} [h]"]
    columns += TAIL_COLUMNS
    if with_pay:
        columns += PAY_COLUMNS

    rows: list[list] = []
    for r, e in recs:
        t = r.totals or {}
        absences = {a["label"]: a for a in t.get("absences", [])}
        row = [e.employee_no or "", e.last_name, e.first_name, CONTRACTS.get(r.contract_type, r.contract_type),
               float(r.fte) if r.fte is not None else None, t.get("work_days", 0), _h(r.norm_minutes),
               _h(r.worked_minutes), _h(r.overtime_50_minutes), _h(r.overtime_100_minutes), _h(r.night_minutes),
               _h(r.sunday_minutes), _h(r.holiday_minutes)]
        for label in labels:
            a = absences.get(label)
            row += [a["days"] if a else 0, _h(a["minutes"]) if a else 0.0]
        row += [_h(r.absence_minutes), len(r.warnings or []), STATUS.get(r.status, r.status)]
        if with_pay:
            p = pay.get(e.id)
            row += [float(p.amount) if p else None, PAY_KINDS.get(p.pay_kind, p.pay_kind) if p else "",
                    p.currency if p else ""]
        rows.append(row)

    notes: list[str] = []
    if not periods.active_lock(db, cid, m):
        notes.append("UWAGA: miesiąc nie jest zablokowany – liczby mogą się jeszcze zmienić.")
    unconfirmed = sum(1 for r, _ in recs if r.status != "confirmed")
    if unconfirmed:
        notes.append(f"UWAGA: niepotwierdzone ewidencje: {unconfirmed}.")
    if not recs:
        notes.append("Brak ewidencji w tym miesiącu (ewidencje powstają przy blokadzie miesiąca).")
    if with_pay:
        notes.append("Wynagrodzenie: składnik podstawowy ważny na koniec miesiąca, bez dodatków i premii.")
    return {"month": periods.month_key(m), "columns": columns, "rows": rows, "notes": notes,
            "with_pay": with_pay, "employees": len(rows)}


def xlsx(data: dict, company: str) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = f"Płace {data['month']}"
    xlsx_append(ws, [f"Zestawienie do płac – {data['month']} – {company}"])
    ws["A1"].font = Font(bold=True, size=13)
    for n in data["notes"]:
        xlsx_append(ws, [n])
        ws.cell(ws.max_row, 1).font = Font(bold=n.startswith("UWAGA"), color="C00000" if n.startswith("UWAGA")
                                           else None)
    ws.append([])
    xlsx_append(ws, data["columns"])
    head = ws.max_row
    for c in ws[head]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="EEEEEE")
        c.alignment = Alignment(wrap_text=True, vertical="top")
    for row in data["rows"]:
        xlsx_append(ws, row)
        for c in ws[ws.max_row]:
            if isinstance(c.value, float):
                c.number_format = "0.00"
    ws.freeze_panes = ws.cell(head + 1, 4)
    for i, col in enumerate(data["columns"], start=1):
        ws.column_dimensions[get_column_letter(i)].width = 22 if i in (2, 3) else max(10, min(18, len(col) // 2 + 4))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _pl(v):
    if isinstance(v, (float, Decimal)):
        return f"{v:.2f}".replace(".", ",")
    return "" if v is None else v


def csv_bytes(data: dict) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerow(csv_safe_row(data["columns"]))
    for row in data["rows"]:
        w.writerow(csv_safe_row(_pl(v) for v in row))
    return ("﻿" + buf.getvalue()).encode("utf-8")
