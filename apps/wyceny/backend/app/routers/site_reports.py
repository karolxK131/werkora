"""Raporty z budowy (Werkora): pracownik na telefonie lub tablecie wybiera budowę (projekt), dopisuje zużyty
materiał i godziny pracy, wysyła raport. Szef widzi raporty w sekcji Projekty z kosztem zlecenia
i drukuje z nich protokół dla klienta do podpisu.

Uprawnienia:
* wysyłanie raportu i lista własnych raportów – każda rola z dostępem do Wycen, także „pracownik”
  (employee). Te trasy NIGDY nie zwracają kosztów ani stawek (permissions.EMPLOYEE_ROUTES, PASS);
* lista wszystkich raportów z kosztami, koszt zlecenia i protokół – rola z dostępem do kosztów
  (właściciel, administrator, kosztorysant); usuwanie raportu – rola z prawem edycji.

Koszt materiału = cena zakupu wybrana jak w wycenie (preferowany dostawca projektu, inaczej najniższa);
kopiowany do raportu w chwili wysłania – późniejsza zmiana cennika nie zmienia rozliczenia.

Godziny i koszt pracy zlecenia (Realizacja, koszt zlecenia, protokół) pochodzą z zatwierdzonych kart Czasu
pracy, liczone stawkami pracowników z Czasu (D-W7, werkora_time.job_labor). Godziny z raportów to tylko
informacja „zgłoszone w raportach”; stawka rodzaju pracy zapisana przy raporcie (labor_cost raportu) jest
szacunkiem i NIE wchodzi do kosztu zlecenia.
"""

from __future__ import annotations

import io
import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from .. import limits as L
from ..auth import audit, costs, current_user, editor
from ..db import get_db
from ..exports.site_protocol import build_site_protocol_pdf
from ..models import (
    LaborTrade,
    Material,
    Project,
    SiteReport,
    SiteReportLabor,
    SiteReportMaterial,
    TenantMember,
    User,
)
from ..services.catalog import choose_price, labor_rate
from ..tenancy import current_tenant
from ..util import get_or_404, to_dict
from .settings import company
from .werkora_time import COST_AFTER_CLOSE, job_labor

router = APIRouter(prefix="/api", tags=["raporty z budowy"])

# Budowy, na które nie wysyła się raportów (oferta odrzucona, projekt w archiwum).
CLOSED_STATUSES = ("rejected", "archived")
# Najpierw zlecenia w realizacji i przyjęte – to na nich pracują ekipy.
SITE_ORDER = {"in_execution": 0, "accepted": 1}
CENT = Decimal("0.01")
# Sensowne granice danych z raportu (2.4, 2.5, 2.10, B7): jedna pozycja materiału nie przekracza 100 tys. jednostek,
# godziny to co najmniej 0,1 h, a data nie jest starsza niż rok (starsze rozliczenia szef wpisuje inaczej).
REPORT_QTY_MAX = Decimal("100000")
MIN_HOURS = Decimal("0.1")
MAX_AGE_DAYS = 366


# ---------------- pracownik: formularz i wysyłanie ----------------


def _members(db: Session) -> list[tuple[int, str]]:
    # tylko aktywni członkowie firmy z uzupełnioną nazwą (konta bez imienia nie nadają się do raportu)
    rows = db.execute(select(User.id, User.name).join(TenantMember, TenantMember.user_id == User.id).where(
        TenantMember.tenant_id == current_tenant(db), TenantMember.active.is_(True), User.active.is_(True),
        User.deleted_at.is_(None), func.length(func.trim(User.name)) > 0)
        .order_by(User.name)).all()
    return [(r[0], r[1].strip()) for r in rows]


@router.get("/site-reports/form")
def report_form(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Dane do formularza raportu: budowy, rodzaje pracy (bez stawek), pracownicy firmy (imię i nazwisko)."""
    projects = db.scalars(select(Project).options(selectinload(Project.client)).where(
        Project.deleted_at.is_(None), Project.status.not_in(CLOSED_STATUSES))).all()
    projects = sorted(projects, key=lambda p: (SITE_ORDER.get(p.status, 9), -(p.updated_at.timestamp())))
    trades = sorted({t for t in db.scalars(select(LaborTrade.name))})
    return {
        "sites": [{"id": p.id, "number": p.number, "name": p.name, "address": p.investment_address,
                   "client_name": p.client.name if p.client else "", "status": p.status} for p in projects],
        "trades": trades,
        "workers": [{"id": uid, "name": name} for uid, name in _members(db)],
        "me": {"id": user.id, "name": user.name},
    }


class MaterialLine(BaseModel):
    material_id: int | None = None
    name: str = Field(default="", max_length=300)  # gdy materiału nie ma w bibliotece
    unit: str = Field(default="szt", max_length=20)
    quantity: Decimal = Field(gt=0, le=REPORT_QTY_MAX, decimal_places=3)


class LaborLine(BaseModel):
    user_id: int | None = None
    worker_name: str = Field(default="", max_length=200)
    trade_name: str = Field(default="", max_length=100)
    hours: Decimal = Field(ge=MIN_HOURS, le=24, decimal_places=2)


class SiteReportIn(BaseModel):
    project_id: int
    report_date: date | None = None
    # klucz idempotencji z klienta (2.1): ponowna wysyłka tego samego raportu nie tworzy duplikatu
    client_request_id: str | None = Field(default=None, min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    note: str = Field(default="", max_length=4000)
    materials: list[MaterialLine] = Field(default_factory=list, max_length=200)
    labor: list[LaborLine] = Field(default_factory=list, max_length=100)


def _default_trade(db: Session, p: Project) -> str:
    """Rodzaj pracy, gdy pracownik go nie wybrał: „Elektryk”, a gdy go nie ma – pierwszy ze stawką na rynku
    projektu (kolejność dodania w bibliotece)."""
    trades = db.scalars(select(LaborTrade).where(LaborTrade.market == p.country, LaborTrade.currency == p.currency,
                                                 LaborTrade.hourly_rate > 0).order_by(LaborTrade.id)).all()
    t = next((x for x in trades if x.name.lower() == "elektryk"), trades[0] if trades else None)
    return t.name if t else ""


def _brief(r: SiteReport) -> dict:
    """Raport bez kosztów – dla pracownika (lista „Moje raporty”)."""
    return {
        "id": r.id, "project_id": r.project_id, "project_name": r.project.name, "project_number": r.project.number,
        "report_date": r.report_date.isoformat(), "note": r.note, "created_at": r.created_at.isoformat(),
        "author_name": r.author.name if r.author else "", "labor_hours": str(r.labor_hours),
        "project_in_trash": r.project.deleted_at is not None,  # zlecenie w koszu – raport oznaczony w interfejsie
        "materials": [{"name": m.name, "unit": m.unit, "quantity": str(m.quantity)} for m in r.materials],
        "labor": [{"worker_name": x.worker_name, "trade_name": x.trade_name, "hours": str(x.hours)} for x in r.labor],
    }


def _existing(db: Session, user: User, key: str | None) -> SiteReport | None:
    if not key:
        return None
    return db.scalar(select(SiteReport).where(SiteReport.author_id == user.id, SiteReport.client_request_id == key))


def _created(r: SiteReport, p: Project, duplicate: bool = False) -> dict:
    out = {"id": r.id, "project_id": p.id, "report_date": r.report_date.isoformat(), "duplicate": duplicate}
    if p.status == "new":
        out["warning"] = "To zlecenie jest jeszcze wyceną (nie zostało przyjęte do realizacji) – raport został zapisany."
    return out


@router.post("/site-reports")
def create_report(body: SiteReportIn, user: User = Depends(current_user), db: Session = Depends(get_db),
                  idempotency_key: str | None = Header(default=None, max_length=64)):
    key = body.client_request_id or (idempotency_key.strip() if idempotency_key else None) or None
    if dup := _existing(db, user, key):  # ten sam raport już przyjęty (zgubiona odpowiedź, ponowna wysyłka)
        return _created(dup, dup.project, duplicate=True)
    p = get_or_404(db, Project, body.project_id, "Nie znaleziono budowy")
    if p.deleted_at is not None or p.status in CLOSED_STATUSES:
        raise HTTPException(409, "Na tę budowę nie można już wysyłać raportów")
    if not body.materials and not body.labor:
        raise HTTPException(422, "Dodaj zużyty materiał albo godziny pracy")
    rd = body.report_date or date.today()
    if rd > date.today():
        raise HTTPException(422, "Data raportu nie może być z przyszłości")
    if rd < date.today() - timedelta(days=MAX_AGE_DAYS):
        raise HTTPException(422, "Data raportu jest zbyt odległa – raport może dotyczyć najwyżej ostatniego roku")
    r = SiteReport(project=p, report_date=rd, author_id=user.id, note=body.note.strip(), currency=p.currency,
                   client_request_id=key)
    for ml in body.materials:
        if ml.material_id is not None:
            m = get_or_404(db, Material, ml.material_id, "Nie znaleziono materiału")
            price = choose_price(db, m, p)
            r.materials.append(SiteReportMaterial(material_id=m.id, name=m.name, unit=m.unit, quantity=ml.quantity,
                                                  unit_cost=price.unit_cost, price_missing=price.missing))
        else:
            name = ml.name.strip()
            if not name:
                raise HTTPException(422, "Podaj nazwę materiału albo wybierz go z listy")
            r.materials.append(SiteReportMaterial(name=name, unit=ml.unit.strip() or "szt", quantity=ml.quantity,
                                                  unit_cost=Decimal("0"), price_missing=True))
    members = dict(_members(db))
    fallback_trade = None
    per_day: dict[object, Decimal] = defaultdict(Decimal)  # godziny jednej osoby w tym raporcie (B7, 2.5)
    for ll in body.labor:
        if ll.user_id is not None:
            if ll.user_id not in members:
                raise HTTPException(404, "Nie znaleziono pracownika w tej firmie")
            name = members[ll.user_id]
            who: object = ("u", ll.user_id)
        else:
            name = ll.worker_name.strip()
            if not name:
                raise HTTPException(422, "Podaj, kto pracował")
            who = ("n", name.lower())
        per_day[who] += ll.hours
        if per_day[who] > 24:
            raise HTTPException(422, f"Pracownik „{name}” ma w tym raporcie ponad 24 godziny w ciągu doby")
        trade = ll.trade_name.strip()
        if not trade:
            if fallback_trade is None:
                fallback_trade = _default_trade(db, p)
            trade = fallback_trade
        rate, _demo = labor_rate(db, trade, p) if trade else (Decimal("0"), False)
        r.labor.append(SiteReportLabor(user_id=ll.user_id, worker_name=name, trade_name=trade, hours=ll.hours,
                                       hourly_rate=rate))
    # ta sama osoba w innych raportach tego dnia (łącznie nie więcej niż 24 h)
    for who, hrs in per_day.items():
        if who[0] != "u":
            continue
        earlier = db.scalar(select(func.coalesce(func.sum(SiteReportLabor.hours), 0))
                            .join(SiteReport, SiteReport.id == SiteReportLabor.report_id)
                            .where(SiteReportLabor.user_id == who[1], SiteReport.report_date == rd)) or 0
        if Decimal(earlier) + hrs > 24:
            raise HTTPException(422, f"Pracownik „{members[who[1]]}” ma już w raportach z {rd.strftime('%d.%m.%Y')} "
                                     f"{Decimal(earlier).normalize():f} h – łącznie nie może mieć więcej niż 24 h na dobę")
    r.material_cost = sum((m.quantity * m.unit_cost for m in r.materials), Decimal("0")).quantize(CENT)
    r.labor_cost = sum((x.hours * x.hourly_rate for x in r.labor), Decimal("0")).quantize(CENT)
    r.labor_hours = sum((x.hours for x in r.labor), Decimal("0"))
    db.add(r)
    try:
        db.flush()
        audit(db, user, "create", "site_report", r.id, project_id=p.id, date=rd.isoformat(),
              materials=len(r.materials), hours=str(r.labor_hours))
        db.commit()
    except IntegrityError:
        # równoległe żądanie z tym samym kluczem wygrało wyścig – zwracamy jego raport
        db.rollback()
        if dup := _existing(db, user, key):
            return _created(dup, dup.project, duplicate=True)
        raise
    return _created(r, p)


@router.get("/site-reports/mine")
def my_reports(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Ostatnie raporty wysłane przez zalogowaną osobę (bez kosztów)."""
    rows = db.scalars(select(SiteReport).where(SiteReport.author_id == user.id).options(*_LOAD)
                      .order_by(SiteReport.report_date.desc(), SiteReport.id.desc()).limit(30))
    return [_brief(r) for r in rows]


_LOAD = (selectinload(SiteReport.materials), selectinload(SiteReport.labor), selectinload(SiteReport.project),
         selectinload(SiteReport.author))


# ---------------- szef: raporty z kosztami, koszt zlecenia ----------------


def _full(r: SiteReport) -> dict:
    d = _brief(r)
    d.update(currency=r.currency, material_cost=str(r.material_cost), labor_cost=str(r.labor_cost),
             total_cost=str(r.material_cost + r.labor_cost))
    d["materials"] = [{**to_dict(m, exclude=("tenant_id",)), "value": str((m.quantity * m.unit_cost).quantize(CENT))}
                      for m in r.materials]
    d["labor"] = [{**to_dict(x, exclude=("tenant_id",)), "value": str((x.hours * x.hourly_rate).quantize(CENT))}
                  for x in r.labor]
    d["price_missing"] = any(m.price_missing for m in r.materials) or any(x.hourly_rate == 0 for x in r.labor)
    return d


@router.get("/site-reports")
def list_reports(project_id: int | None = None, limit: int = Query(default=50, ge=1, le=200),
                 offset: int = Query(default=0, ge=0), _: User = Depends(costs), db: Session = Depends(get_db)):
    """Raporty z kosztami, stronicowane (B5): `total` to faktyczna liczba, `items` – bieżąca strona."""
    stmt = select(SiteReport).options(*_LOAD)
    count = select(func.count(SiteReport.id))
    if project_id is not None:
        stmt = stmt.where(SiteReport.project_id == project_id)
        count = count.where(SiteReport.project_id == project_id)
    rows = db.scalars(stmt.order_by(SiteReport.report_date.desc(), SiteReport.id.desc()).limit(limit).offset(offset))
    return {"items": [_full(r) for r in rows], "total": db.scalar(count) or 0, "limit": limit, "offset": offset}


def _labor_fields(p: Project, reports: list[SiteReport], t: dict) -> dict:
    """Praca zlecenia z kart Czasu (t = job_labor) obok godzin zgłoszonych w raportach (tylko informacja)."""
    in_pln = p.currency == "PLN"  # koszt z Czasu pracy jest w PLN – nie mieszamy walut
    note = t.get("message") or (COST_AFTER_CLOSE if t["cost_pending"] else None)
    if t["available"] and not in_pln and Decimal(t["labor_cost"]) > 0:
        note = "Koszt pracy z Czasu pracy jest w PLN – nie dodano go do kosztu zlecenia w innej walucie"
    return {
        "labor_source": "time", "time_available": t["available"],
        "labor_hours": t["approved_hours"], "pending_hours": t["pending_hours"],
        "labor_cost": t["labor_cost"] if in_pln else "0.00", "labor_cost_pending": t["cost_pending"],
        "labor_cost_pln": t["labor_cost"], "labor_message": note,
        "reported_hours": str(sum((r.labor_hours for r in reports), Decimal("0"))),
    }


def _project_cost(p: Project, reports: list[SiteReport], t: dict) -> dict:
    mat = sum((r.material_cost for r in reports), Decimal("0"))
    lf = _labor_fields(p, reports, t)
    lab = Decimal(lf["labor_cost"])
    return {
        "project_id": p.id, "project_number": p.number, "project_name": p.name, "status": p.status,
        "project_in_trash": p.deleted_at is not None,
        "client_name": p.client.name if p.client else "", "currency": p.currency,
        "reports": len(reports), "material_cost": str(mat), "total_cost": str(mat + lab), **lf,
        "estimate_net": str(p.total_net), "estimate_cost": str(p.total_cost),
        "last_report": max((r.report_date for r in reports), default=None),
    }


@router.get("/site-reports/summary")
def cost_summary(_: User = Depends(costs), db: Session = Depends(get_db)):
    """Koszt każdego zlecenia z raportów z budowy (materiał + praca) obok wartości wyceny."""
    by_project: dict[int, list[SiteReport]] = defaultdict(list)
    for r in db.scalars(select(SiteReport)):
        by_project[r.project_id].append(r)
    if not by_project:
        return []
    projects = db.scalars(select(Project).options(selectinload(Project.client))
                          .where(Project.id.in_(by_project))).all()
    labor = job_labor(db, current_tenant(db), [p.id for p in projects])
    out = [_project_cost(p, by_project[p.id], labor[p.id]) for p in projects]
    return sorted(out, key=lambda x: x["last_report"], reverse=True)


@router.get("/projects/{pid}/site-costs")
def project_site_costs(pid: int, _: User = Depends(costs), db: Session = Depends(get_db)):
    p = get_or_404(db, Project, pid, "Nie znaleziono projektu")
    reports = db.scalars(select(SiteReport).where(SiteReport.project_id == p.id)).all()
    return _project_cost(p, list(reports), job_labor(db, current_tenant(db), [p.id])[p.id])


@router.delete("/site-reports/{rid}")
def delete_report(rid: int, user: User = Depends(editor), db: Session = Depends(get_db)):
    r = get_or_404(db, SiteReport, rid, "Nie znaleziono raportu")
    audit(db, user, "delete", "site_report", r.id, project_id=r.project_id, date=r.report_date.isoformat(),
          author_id=r.author_id, material_cost=str(r.material_cost), labor_cost=str(r.labor_cost))
    db.delete(r)
    db.commit()
    return {"ok": True}


# ---------------- protokół dla klienta (PDF do podpisu) ----------------


class ProtocolIn(BaseModel):
    report_ids: list[int] | None = Field(default=None, max_length=500)  # brak = wszystkie raporty zlecenia
    date_from: date | None = None
    date_to: date | None = None
    title: str = Field(default="Protokół wykonanych prac", min_length=1, max_length=120)
    amount_net: Decimal | None = Field(default=None, ge=0, le=L.MONEY_MAX)  # kwota do zapłaty wpisana przez szefa
    show_workers: bool = True
    notes: str = Field(default="", max_length=4000)


def _safe(s: str) -> str:
    return re.sub(r"[^\w.-]+", "_", s)[:80] or "protokol"


@router.post("/projects/{pid}/site-protocol")
def site_protocol(pid: int, body: ProtocolIn, user: User = Depends(costs), db: Session = Depends(get_db)):
    """Protokół dla klienta: zużyte materiały (ilości) i godziny pracy z raportów, miejsca na podpisy.
    Bez cen zakupu i stawek – kwotę do zapłaty (opcjonalnie) wpisuje szef."""
    p = get_or_404(db, Project, pid, "Nie znaleziono projektu")
    stmt = select(SiteReport).where(SiteReport.project_id == p.id).options(*_LOAD)
    if body.date_from:
        stmt = stmt.where(SiteReport.report_date >= body.date_from)
    if body.date_to:
        stmt = stmt.where(SiteReport.report_date <= body.date_to)
    reports = list(db.scalars(stmt.order_by(SiteReport.report_date, SiteReport.id)))
    if body.report_ids is not None:
        wanted = set(body.report_ids)
        found = {r.id for r in reports}
        if wanted - found:
            raise HTTPException(404, "Nie znaleziono raportu w tym zleceniu")
        reports = [r for r in reports if r.id in wanted]
    if not reports:
        raise HTTPException(422, "Brak raportów z budowy w wybranym okresie")
    # materiały zsumowane po nazwie i jednostce; godziny po pracowniku i rodzaju pracy
    mats: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    for r in reports:
        for m in r.materials:
            mats[(m.name, m.unit)] += m.quantity
    # godziny pracy z zatwierdzonych kart Czasu pracy (D-W7) – cały okres zlecenia (karty nie mają raportowej daty
    # w tym zestawieniu); godziny z raportów tylko jako informacja
    t = job_labor(db, current_tenant(db), [p.id])[p.id]
    work: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    for e in t["employees"]:
        h = Decimal(e["approved_hours"])
        if h > 0:
            work[(e["name"] if body.show_workers else "", "")] += h
    reported = sum((r.labor_hours for r in reports), Decimal("0"))
    c = company(db)
    days = sorted({r.report_date for r in reports})
    pdf = build_site_protocol_pdf(
        company=to_dict(c, exclude=("logo",)), logo=c.logo,
        project={"number": p.number, "name": p.name, "address": p.investment_address, "currency": p.currency,
                 "vat_rate": p.vat_rate, "client": to_dict(p.client) if p.client else {}},
        title=body.title.strip(), period=(days[0], days[-1]),
        materials=[{"name": k[0], "unit": k[1], "quantity": v} for k, v in sorted(mats.items())],
        labor=[{"worker": k[0], "trade": k[1], "hours": v} for k, v in sorted(work.items())],
        total_hours=sum(work.values(), Decimal("0")),
        labor_note=None if work else t["message"], reported_hours=reported,
        diary=[{"date": r.report_date, "note": r.note} for r in reports if r.note],
        amount_net=body.amount_net, notes=body.notes.strip(),
        issued=datetime.now(timezone.utc).date(),
    )
    audit(db, user, "site_protocol", "project", p.id, project_id=p.id, reports=[r.id for r in reports],
          amount_net=str(body.amount_net) if body.amount_net is not None else None)
    db.commit()
    fname = f"protokol-{_safe(p.number)}.pdf"
    headers = {"Content-Disposition": f'attachment; filename="{fname}"'}
    if p.deleted_at is not None:
        headers["X-Project-In-Trash"] = "1"  # zlecenie jest w koszu – protokół oznaczony
    return StreamingResponse(io.BytesIO(pdf), media_type="application/pdf", headers=headers)


# ---------------- realizacja: wycena a rzeczywiste koszty ----------------


@router.get("/projects/{pid}/plan-vs-actual")
def plan_vs_actual(pid: int, _: User = Depends(costs), db: Session = Depends(get_db)):
    """Zestawienie wyceny z realizacją: koszt materiału i robocizny z kosztorysu obok kosztów z raportów
    z budowy; materiały pozycja po pozycji (plan / zużyto) oraz materiał dodatkowy spoza wyceny.
    Materiał z raportu łączony z kosztorysem po nazwie i jednostce (oba są kopią nazwy z biblioteki)."""
    from .projects import load_project
    from ..services.estimate import calculate_project

    p = load_project(db, pid)
    _res, calc = calculate_project(p)
    reports = list(db.scalars(select(SiteReport).where(SiteReport.project_id == p.id).options(*_LOAD)))

    plan: dict[tuple[str, str], dict] = {}
    for s in calc["sections"]:
        for it in s["items"]:
            for ln in it["lines"]:
                if ln["kind"] != "material":
                    continue
                row = plan.setdefault((ln["name"], ln["unit"]), {"qty": Decimal("0"), "cost": Decimal("0")})
                row["qty"] += Decimal(ln["quantity"])
                row["cost"] += Decimal(ln["cost"])
    used: dict[tuple[str, str], dict] = {}
    workers: dict[str, dict] = {}
    for r in reports:
        for m in r.materials:
            row = used.setdefault((m.name, m.unit), {"qty": Decimal("0"), "cost": Decimal("0"), "missing": False})
            row["qty"] += m.quantity
            row["cost"] += m.quantity * m.unit_cost
            row["missing"] |= m.price_missing
        for x in r.labor:  # tylko informacja „zgłoszone w raportach” – koszt pracy idzie z kart Czasu (D-W7)
            w = workers.setdefault(x.worker_name, {"hours": Decimal("0")})
            w["hours"] += x.hours

    materials = []
    # najpierw materiał zużyty na budowie (to, co szef sprawdza), potem reszta z wyceny
    for key in sorted(set(plan) | set(used), key=lambda k: (k not in used, k)):
        pl, us = plan.get(key), used.get(key)
        materials.append({
            "name": key[0], "unit": key[1], "extra": pl is None,
            "planned_qty": str(pl["qty"].quantize(Decimal("0.001"))) if pl else "0",
            "planned_cost": str(pl["cost"].quantize(CENT)) if pl else "0.00",
            "used_qty": str(us["qty"].normalize()) if us else "0",
            "used_cost": str(us["cost"].quantize(CENT)) if us else "0.00",
            "price_missing": bool(us and us["missing"]),
        })
    c = calc["costs"]
    act_mat = sum((r.material_cost for r in reports), Decimal("0"))
    t = job_labor(db, current_tenant(db), [p.id])[p.id]
    lf = _labor_fields(p, reports, t)
    act_lab = Decimal(lf["labor_cost"])
    return {
        "project_id": p.id, "status": p.status, "currency": p.currency, "reports": len(reports),
        "estimate": {"net": calc["net"], "material_cost": c.get("M", "0"), "labor_cost": c.get("R", "0"),
                     "other_cost": str(sum((Decimal(c.get(k, "0")) for k in ("S", "T", "D")), Decimal("0"))),
                     "cost_total": calc["cost_total"], "labor_hours": calc["labor_hours"]},
        "actual": {"material_cost": str(act_mat), "labor_cost": str(act_lab), "cost_total": str(act_mat + act_lab),
                   "labor_hours": lf["labor_hours"], "pending_hours": lf["pending_hours"],
                   "reported_hours": lf["reported_hours"], "labor_source": "time",
                   "labor_message": lf["labor_message"], "labor_cost_pending": lf["labor_cost_pending"]},
        "time": {k: t[k] for k in ("available", "approved_hours", "pending_hours", "labor_cost", "cost_months",
                                   "cost_pending", "projects", "message")},
        "materials": materials,
        # godziny pracowników z kart Czasu (zatwierdzone / oczekujące), bez kosztu na osobę
        "workers": t["employees"],
        "reported_workers": [{"name": k, "hours": str(v["hours"])} for k, v in sorted(workers.items())],
    }
