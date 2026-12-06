"""Koszty pracy w miesiącu: wyliczenie (na bieżąco), przeliczenie na PLN, zamrożenie przy blokadzie
(CURRENCY_DESIGN.md §3–6). Kwoty widzi wyłącznie szef (D-06) – trasy wymagają `cost.view`.

- Koszty niezamrożone (`provisional`) liczone przy każdym odczycie z zatwierdzonych kart i bieżących
  warunków wynagrodzenia; kurs wg polityki (ostatnia tabela ≤ koniec miesiąca, a dla trwającego miesiąca
  najnowsza dostępna – „szacunek”).
- Blokada miesiąca zamraża wiersze (`labor_costs`, status `frozen`) z kopią kursu, numerem tabeli i źródłem.
  Nowy kurs ani zmiana stawki z datą wsteczną nie zmieniają zamrożonego miesiąca (C-05).
- Brak kursu dla waluty → blokada miesiąca niemożliwa (C-07).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..core.audit import audit
from ..currency.models import Currency
from ..currency.rates import RateInfo, rate_for
from ..employees.models import Employee
from ..employees.service import today
from ..identity.models import User
from ..org.models import PublicHoliday
from ..pay.models import PayTerms
from ..projects.models import Project
from ..worktime.models import Timesheet, TimesheetDay
from ..worktime.records import month_dates, month_end, norm_minutes
from .calc import CALC_VERSION, CostDay, CostRow, Term, labor_cost, money
from .models import LaborCost

CATEGORY_LABELS = {"project": "projekt", "internal": "prace wewnętrzne", "other": "inne",
                   "unallocated": "bez projektu", "unassigned": "nieprzypisane (pensja)", "fixed": "składnik stały",
                   "additional": "składnik dodatkowy"}


def _terms(db: Session, company_id: int, m: date) -> dict[int, list[Term]]:
    end = month_end(m)
    out: dict[int, list[Term]] = defaultdict(list)
    for p in db.scalars(select(PayTerms).where(
            PayTerms.company_id == company_id, PayTerms.status.in_(("active", "superseded")),
            PayTerms.valid_from <= end, or_(PayTerms.valid_to.is_(None), PayTerms.valid_to >= m))
            .order_by(PayTerms.valid_from)):
        out[p.employee_id].append(Term(p.id, p.component, p.pay_kind, p.amount, p.currency, p.valid_from,
                                       p.valid_to, p.cost_hourly_rate, p.employer_cost_factor))
    return out


def _days(db: Session, company_id: int, m: date) -> dict[int, list[CostDay]]:
    rows = db.scalars(select(TimesheetDay).join(Timesheet, Timesheet.id == TimesheetDay.timesheet_id).where(
        TimesheetDay.company_id == company_id, TimesheetDay.work_date.between(m, month_end(m)),
        Timesheet.status.in_(("approved", "locked")), TimesheetDay.worked_minutes > 0))
    out: dict[int, list[CostDay]] = defaultdict(list)
    for d in rows:
        out[d.employee_id].append(CostDay(d.work_date, d.worked_minutes,
                                          [(a.category, a.project_id, a.minutes) for a in d.allocations]))
    return out


def _pending(db: Session, company_id: int, m: date) -> int:
    from ..worktime.periods import _weeks

    return len(list(db.scalars(select(Timesheet.id).where(
        Timesheet.company_id == company_id, Timesheet.week_start.in_(_weeks(m)),
        Timesheet.status.in_(("draft", "submitted", "rejected"))))))


def reference_date(m: date) -> tuple[date, bool]:
    """Dzień odniesienia kursu i czy to szacunek (miesiąc jeszcze trwa)."""
    end = month_end(m)
    return (end, False) if end < today() else (today(), True)


def compute(db: Session, company_id: int, m: date, fetch: bool = True) -> tuple[list[dict], dict, list[str]]:
    """Wiersze kosztu (niezamrożone) z przeliczeniem na PLN, kursy i waluty bez kursu."""
    dates = month_dates(m)
    holidays = dict(db.execute(select(PublicHoliday.date, PublicHoliday.name).where(
        PublicHoliday.country == "PL", PublicHoliday.date.between(m, month_end(m)))).all())
    full_norm = norm_minutes(dates, {d: 1.0 for d in dates}, holidays)
    units = dict(db.execute(select(Currency.code, Currency.minor_units)).all())
    terms, days = _terms(db, company_id, m), _days(db, company_id, m)
    ref, _ = reference_date(m)
    rates: dict[str, RateInfo | None] = {}
    out: list[dict] = []
    for emp_id, emp_terms in terms.items():
        for r in labor_cost(m, days.get(emp_id, []), emp_terms, full_norm, units):
            if r.currency not in rates:
                rates[r.currency] = rate_for(db, company_id, r.currency, ref, fetch=fetch)
            out.append(_row(emp_id, r, rates[r.currency]))
    missing = sorted(c for c, v in rates.items() if v is None)
    return out, {c: v for c, v in rates.items() if v is not None}, missing


def _row(emp_id: int, r: CostRow, fx: RateInfo | None) -> dict:
    pln = money(r.amount * fx.rate) if fx else None
    factor = r.employer_cost_factor
    return {"employee_id": emp_id, "project_id": r.project_id, "category": r.category, "minutes": r.minutes,
            "currency": r.currency, "amount": r.amount, "unit_rate": r.unit_rate, "pay_kind": r.pay_kind,
            "pay_terms_id": r.pay_terms_id, "default_rate": r.default_rate,
            "rate": fx.rate if fx else None, "rate_date": fx.effective_date if fx else None,
            "table_no": fx.table_no if fx else None, "rate_source": fx.source if fx else None,
            "exchange_rate_id": fx.exchange_rate_id if fx else None, "amount_pln": pln,
            "employer_cost_pln": money(pln * factor) if pln is not None and factor else None}


# ---------------- zamrażanie ----------------


def frozen_rows(db: Session, company_id: int, m: date) -> list[LaborCost]:
    return list(db.scalars(select(LaborCost).where(LaborCost.company_id == company_id, LaborCost.period_month == m,
                                                   LaborCost.status == "frozen")))


def freeze(db: Session, user: User, m: date) -> int:
    rows, _, missing = compute(db, user.company_id, m)
    if missing:
        raise HTTPException(409, f"Brak kursu waluty: {', '.join(missing)} – pobierz kursy NBP albo wpisz kurs "
                                 "ręczny, potem zablokuj miesiąc")
    for x in frozen_rows(db, user.company_id, m):
        x.status = "superseded"
    for r in rows:
        db.add(LaborCost(company_id=user.company_id, employee_id=r["employee_id"], period_month=m,
                         project_id=r["project_id"], category=r["category"], minutes=r["minutes"],
                         pay_terms_id=r["pay_terms_id"], pay_kind=r["pay_kind"], unit_rate=r["unit_rate"],
                         default_rate=r["default_rate"], currency=r["currency"], amount=r["amount"],
                         exchange_rate_id=r["exchange_rate_id"], rate_used=r["rate"], rate_date=r["rate_date"],
                         rate_table_no=r["table_no"], rate_source=r["rate_source"], amount_pln=r["amount_pln"],
                         employer_cost_pln=r["employer_cost_pln"], status="frozen", calc_version=CALC_VERSION,
                         frozen_by=user.id))
    db.flush()
    return len(rows)


def unfreeze(db: Session, user: User, m: date, reason: str) -> int:
    rows = frozen_rows(db, user.company_id, m)
    for x in rows:
        x.status = "superseded"
    if rows:
        audit(db, user, "unfreeze", "labor_costs", None, month=m.isoformat(), reason=reason, rows=len(rows),
              amount_pln=str(sum((x.amount_pln for x in rows), Decimal(0))))
    return len(rows)


def missing_rates(db: Session, company_id: int, m: date) -> list[str]:
    return compute(db, company_id, m)[2]


# ---------------- raport ----------------


def _frozen_as_dicts(rows: list[LaborCost]) -> tuple[list[dict], dict]:
    out, fx = [], {}
    for x in rows:
        out.append({"employee_id": x.employee_id, "project_id": x.project_id, "category": x.category,
                    "minutes": x.minutes, "currency": x.currency, "amount": x.amount, "unit_rate": x.unit_rate,
                    "pay_kind": x.pay_kind, "default_rate": x.default_rate, "rate": x.rate_used,
                    "rate_date": x.rate_date, "table_no": x.rate_table_no, "rate_source": x.rate_source,
                    "amount_pln": x.amount_pln, "employer_cost_pln": x.employer_cost_pln})
        if x.currency != "PLN":
            fx[x.currency] = {"currency": x.currency, "rate": str(x.rate_used), "effective_date": x.rate_date,
                              "table_no": x.rate_table_no, "source": x.rate_source}
    return out, fx


def _group(rows: list[dict], key, name) -> list[dict]:
    groups: dict = {}
    for r in rows:
        k = key(r)
        g = groups.setdefault(k, {"key": k, "name": name(r), "minutes": 0, "by_currency": defaultdict(Decimal),
                                  "amount_pln": Decimal(0), "employer_cost_pln": Decimal(0),
                                  "employer_cost_complete": True, "default_rate": False, "missing_rate": False})
        g["minutes"] += r["minutes"]
        g["by_currency"][r["currency"]] += r["amount"]
        if r["amount_pln"] is None:
            g["missing_rate"] = True
        else:
            g["amount_pln"] += r["amount_pln"]
        if r["employer_cost_pln"] is None:
            g["employer_cost_complete"] = False
        else:
            g["employer_cost_pln"] += r["employer_cost_pln"]
        g["default_rate"] |= r["default_rate"]
    out = []
    for g in groups.values():
        g["by_currency"] = {c: str(v) for c, v in sorted(g["by_currency"].items())}
        g["amount_pln"] = str(g["amount_pln"])
        g["employer_cost_pln"] = str(g["employer_cost_pln"]) if g["employer_cost_pln"] else None
        out.append(g)
    return sorted(out, key=lambda g: (g["name"] or "").lower())


def report(db: Session, user: User, m: date) -> dict:
    frozen = frozen_rows(db, user.company_id, m)
    _, estimated = reference_date(m)
    if frozen:
        rows, fx = _frozen_as_dicts(frozen)
        missing, status, estimated = [], "frozen", False
    else:
        rows, rates, missing = compute(db, user.company_id, m)
        fx = {c: v.as_dict() for c, v in rates.items() if c != "PLN"}
        status = "provisional"
    emp_ids = {r["employee_id"] for r in rows}
    proj_ids = {r["project_id"] for r in rows if r["project_id"]}
    emps = {e.id: e.full_name for e in db.scalars(select(Employee).where(Employee.id.in_(emp_ids or {-1})))}
    projs = {p.id: (f"{p.number} · {p.name}" if p.number else p.name)
             for p in db.scalars(select(Project).where(Project.id.in_(proj_ids or {-1})))}
    for r in rows:
        r["employee_name"] = emps.get(r["employee_id"], "?")
        r["project_name"] = projs.get(r["project_id"]) if r["project_id"] else None
        r["category_label"] = CATEGORY_LABELS.get(r["category"], r["category"])

    by_employee = _group(rows, lambda r: r["employee_id"], lambda r: r["employee_name"])
    by_project = _group(rows, lambda r: r["project_id"] or f"_{r['category']}",
                        lambda r: r["project_name"] or CATEGORY_LABELS.get(r["category"], r["category"]))
    totals = _group(rows, lambda r: 0, lambda r: "Razem")
    detail = [{**r, **{k: (str(v) if isinstance(v, Decimal) else v) for k, v in r.items()}} for r in rows]
    detail.sort(key=lambda r: (r["employee_name"], r["project_name"] or "~", r["category"]))
    return {"month": f"{m.year:04d}-{m.month:02d}", "status": status, "estimated": estimated,
            "pending_timesheets": _pending(db, user.company_id, m), "missing_rates": missing,
            "fx": sorted(fx.values(), key=lambda f: f["currency"]), "by_employee": by_employee,
            "by_project": by_project, "totals": totals[0] if totals else None, "rows": detail}
