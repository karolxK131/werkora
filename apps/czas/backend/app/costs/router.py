"""Raport kosztów pracy (tylko szef – D-06)."""

from __future__ import annotations

import io

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..core.security import require
from ..identity.models import User
from ..org.models import Company
from ..worktime.periods import parse_month
from . import service

router = APIRouter(prefix="/api/v1/costs", tags=["koszty"])
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/{month}")
def costs(month: str, user: User = Depends(require("cost.view")), db: Session = Depends(get_db)):
    out = service.report(db, user, parse_month(month))
    db.commit()  # kursy dociągnięte z NBP zostają w bazie
    return out


def _sheet(wb, title: str, header: list[str], rows: list[list]) -> None:
    ws = wb.create_sheet(title)
    ws.append(header)
    for c in ws[1]:
        c.font, c.fill = Font(bold=True), PatternFill("solid", fgColor="EEEEEE")
    for r in rows:
        ws.append(r)
    for row in ws.iter_rows():
        for c in row:
            if isinstance(c.value, str):
                c.data_type = "s"  # tekst nigdy jako formuła
    for col in ws.columns:
        longest = max(len(str(c.value or "")) for c in col)
        ws.column_dimensions[col[0].column_letter].width = max(10, min(40, longest + 2))


def _num(v):
    return float(v) if v not in (None, "") else None


@router.get("/{month}/export")
def export(month: str, format: str = Query(default="xlsx", pattern="^(xlsx|csv)$"),
           user: User = Depends(require("cost.view")), db: Session = Depends(get_db)):
    m = parse_month(month)
    rep = service.report(db, user, m)
    db.commit()
    company = db.get(Company, user.company_id).name
    wb = Workbook()
    ws = wb.active
    ws.title = "Informacje"
    status = "zamrożone (miesiąc zablokowany)" if rep["status"] == "frozen" else (
        "szacunek – miesiąc trwa" if rep["estimated"] else "niezamrożone")
    for row in (["Koszty pracy", rep["month"]], ["Firma", company], ["Status", status],
                ["Koszt operacyjny (PLN, kurs wg polityki firmy) – bez podatków i składek"]):
        ws.append(row)
    ws.append([])
    ws.append(["Waluta", "Kurs", "Data kursu", "Tabela", "Źródło"])
    for f in rep["fx"]:
        ws.append([f["currency"], _num(f["rate"]), str(f["effective_date"] or ""), f["table_no"] or "",
                   f["source"] or ""])
    currencies = sorted({c for g in rep["by_employee"] for c in g["by_currency"]})

    def group_rows(groups):
        return [[g["name"], round(g["minutes"] / 60, 2)] + [_num(g["by_currency"].get(c)) for c in currencies]
                + [_num(g["amount_pln"]), _num(g["employer_cost_pln"])] for g in groups]

    head = (["Nazwa", "Godziny"] + [f"Koszt {c}" for c in currencies]
            + ["Razem PLN (po kursie)", "Szac. koszt pracodawcy PLN"])
    _sheet(wb, "Pracownicy", head, group_rows(rep["by_employee"]))
    _sheet(wb, "Projekty", head, group_rows(rep["by_project"]))
    detail_head = ["Pracownik", "Projekt / pozycja", "Godziny", "Stawka", "Waluta", "Kwota", "Kurs",
                   "Data kursu", "Tabela", "Źródło", "Kwota PLN"]
    detail = [[r["employee_name"], r["project_name"] or r["category_label"], round(r["minutes"] / 60, 2),
               _num(r["unit_rate"]), r["currency"], _num(r["amount"]), _num(r["rate"]), str(r["rate_date"] or ""),
               r["table_no"] or "", r["rate_source"] or "", _num(r["amount_pln"])] for r in rep["rows"]]
    if format == "csv":  # CSV: arkusz „Szczegóły” (separator „;”, UTF-8 z BOM – Excel czyta polskie znaki)
        import csv

        out = io.StringIO()
        w = csv.writer(out, delimiter=";")
        w.writerow(detail_head)
        for row in detail:
            w.writerow(["'" + c if isinstance(c, str) and c[:1] in "=+-@" else c for c in row])
        return Response(("\ufeff" + out.getvalue()).encode("utf-8"), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="koszty_{rep["month"]}.csv"'})
    _sheet(wb, "Szczegóły", detail_head, detail)
    buf = io.BytesIO()
    wb.save(buf)
    return Response(buf.getvalue(), media_type=XLSX,
                    headers={"Content-Disposition": f'attachment; filename="koszty_{rep["month"]}.xlsx"'})
