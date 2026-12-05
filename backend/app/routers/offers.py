"""Oferty PDF, eksport Excel, dashboard, kopia zapasowa."""

from __future__ import annotations

import io
import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..auth import EDITOR_ROLES, admin, audit, current_user, editor
from .. import markets as M
from ..db import Base, get_db
from ..exports.pdf import build_offer_pdf
from ..exports.xlsx import build_estimate_xlsx
from ..models import Offer, Project, ProjectVersion, User
from ..services import versions as V
from ..services.estimate import calculate_data, calculate_project, missing_prices, project_to_dict
from ..util import get_or_404, jsonable, to_dict
from .projects import load_project
from .settings import company

router = APIRouter(prefix="/api", tags=["oferty"])


def _safe(name: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in name)


class OfferIn(BaseModel):
    kind: Literal["detailed", "simple"] = "detailed"
    language: Literal["pl", "de"] | None = None
    reveal_breakdown: bool = False
    include_variants: bool = False
    mark_sent: bool = False
    # E1-14: oferta z brakami cen tylko po świadomym potwierdzeniu
    accept_missing_prices: bool = False


def _variants(db: Session, p: Project) -> list[dict]:
    if not p.variant_group:
        return []
    out = []
    for v in db.scalars(select(Project).where(Project.variant_group == p.variant_group,
                                              Project.deleted_at.is_(None)).order_by(Project.id)):
        _, rj = calculate_project(load_project(db, v.id))
        out.append({"name": v.name, "variant_name": v.variant_name, "net": rj["net"], "gross": rj["gross"]})
    return out


def _render(db: Session, offer: Offer, v: ProjectVersion, body: OfferIn) -> bytes:
    c = company(db)
    _, calc = calculate_data(v.data)
    p = db.get(Project, offer.project_id)
    return build_offer_pdf(
        company=to_dict(c, exclude=("logo",)), logo=c.logo,
        offer={"number": offer.number, "issued": offer.issued_at.date().isoformat(),
               "valid_until": offer.valid_until.isoformat() if offer.valid_until else None,
               "language": offer.language},
        data=v.data, calc=calc, kind=offer.kind, reveal_breakdown=body.reveal_breakdown,
        variants=_variants(db, p) if body.include_variants else None)


@router.post("/projects/{pid}/offers")
def create_offer(pid: int, body: OfferIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    """Tworzy ofertę: zapisuje wersję projektu (stan zamrożony) i generuje PDF."""
    p = load_project(db, pid)
    M.require_market(p.country)
    if body.language:
        M.require_language(body.language)
    _, rj = calculate_data(project_to_dict(p))
    if not any(s["items"] for s in rj["sections"]):
        raise HTTPException(422, "Projekt nie zawiera pozycji")
    missing = missing_prices(rj)
    if missing and not body.accept_missing_prices:
        more = f" (i {len(missing) - 5} więcej)" if len(missing) > 5 else ""
        raise HTTPException(422, f"Brakuje cen w {len(missing)} miejscach: " + "; ".join(missing[:5]) + more +
                            ". Uzupełnij ceny albo zaznacz „Generuj mimo braków cen”.")
    c = company(db)
    count = db.scalar(select(func.count()).select_from(Offer).where(Offer.project_id == pid)) or 0
    v = V.create_version(db, p, f"Oferta {count + 1} ({'szczegółowa' if body.kind == 'detailed' else 'uproszczona'})",
                         user.id)
    lang = body.language or p.offer_language
    offer = Offer(project_id=pid, version_id=v.id, number=f"{p.number}/O{count + 1}", kind=body.kind,
                  language=lang, currency=p.currency,
                  valid_until=date.today() + timedelta(days=c.offer_validity_days or 30),
                  net=Decimal(rj["net"]), gross=Decimal(rj["gross"]), created_by=user.id)
    db.add(offer)
    db.flush()
    pdf = _render(db, offer, v, body)
    if body.mark_sent and p.status in ("new", "in_progress", "ready"):
        p.status = "sent"
    audit(db, user, "create_offer", "offer", offer.id, project_id=pid, number=offer.number, kind=body.kind,
          net=rj["net"], version=v.number, missing_prices=len(missing))
    db.commit()
    return StreamingResponse(io.BytesIO(pdf), media_type="application/pdf",
                             headers={"Content-Disposition": f'attachment; filename="{_safe(offer.number)}.pdf"',
                                      "X-Offer-Id": str(offer.id)})


@router.get("/offers")
def list_offers(project_id: int | None = None, limit: int = 50, _: User = Depends(current_user),
                db: Session = Depends(get_db)):
    stmt = select(Offer).options(selectinload(Offer.project)).order_by(Offer.issued_at.desc()).limit(limit)
    if project_id:
        stmt = stmt.where(Offer.project_id == project_id)
    return [{**to_dict(o), "project_name": o.project.name, "project_number": o.project.number,
             "project_status": o.project.status} for o in db.scalars(stmt)]


@router.get("/offers/{oid}/pdf")
def offer_pdf(oid: int, reveal_breakdown: bool = False, include_variants: bool = False,
              user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Ponowne pobranie oferty – zawsze z zamrożonej wersji, więc treść się nie zmienia."""
    if reveal_breakdown and user.role_level not in EDITOR_ROLES:
        # H-02 / E1-06: rozbicie kosztów (M/R/S, narzuty) tylko dla ról edytujących
        raise HTTPException(403, "Rozbicie kosztów w ofercie jest dostępne tylko dla administratora i kosztorysanta")
    o = get_or_404(db, Offer, oid, "Nie znaleziono oferty")
    v = db.get(ProjectVersion, o.version_id)
    pdf = _render(db, o, v, OfferIn(kind=o.kind, reveal_breakdown=reveal_breakdown,
                                    include_variants=include_variants))
    return StreamingResponse(io.BytesIO(pdf), media_type="application/pdf",
                             headers={"Content-Disposition": f'attachment; filename="{_safe(o.number)}.pdf"'})


@router.get("/projects/{pid}/export/xlsx")
def export_xlsx(pid: int, version_id: int | None = None, _: User = Depends(current_user),
                db: Session = Depends(get_db)):
    p = load_project(db, pid)
    if version_id:
        v = get_or_404(db, ProjectVersion, version_id, "Nie znaleziono wersji")
        data = v.data
    else:
        data = project_to_dict(p)
    _, calc = calculate_data(data)
    content = build_estimate_xlsx(data, calc)
    return StreamingResponse(io.BytesIO(content),
                             media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{_safe(p.number)}.xlsx"'})


# ---------- dashboard ----------


@router.get("/dashboard")
def dashboard(_: User = Depends(current_user), db: Session = Depends(get_db)):
    # H-03 / E1-07: sumy tylko w jednej walucie raportowej. Projekty w innych walutach (np. EUR z wyłączonego
    # rynku DE) nie są dodawane do kwot PLN; zwracamy ich liczbę, żeby nie zniknęły bez śladu.
    all_projects = db.scalars(select(Project).where(Project.deleted_at.is_(None))
                              .options(selectinload(Project.client))).all()
    projects = [p for p in all_projects if p.currency == M.REPORT_CURRENCY]
    excluded = len(all_projects) - len(projects)
    by_status: dict[str, int] = {}
    for p in projects:
        by_status[p.status] = by_status.get(p.status, 0) + 1
    current = [p for p in projects if p.status in ("new", "in_progress", "ready")]
    sent_states = ("sent", "awaiting", "accepted", "rejected", "in_execution", "completed")
    sent = [p for p in projects if p.status in sent_states]
    accepted = [p for p in projects if p.status in ("accepted", "in_execution", "completed")]
    rejected = [p for p in projects if p.status == "rejected"]
    decided = len(accepted) + len(rejected)

    def total(ps, attr="total_net"):
        return str(sum((getattr(p, attr) for p in ps), Decimal("0")))

    offers_value = total([p for p in projects if p.status != "archived"])
    pipeline = [p for p in projects if p.status in ("sent", "awaiting")]
    # Szacowany przychód = zaakceptowane + oczekujące ważone skutecznością (jawna, prosta reguła)
    win_rate = Decimal(len(accepted)) / Decimal(decided) if decided else Decimal("0")
    est_revenue = sum((p.total_net for p in accepted), Decimal("0")) + \
        sum((p.total_net for p in pipeline), Decimal("0")) * win_rate
    est_margin = sum((p.total_margin for p in accepted), Decimal("0")) + \
        sum((p.total_margin for p in pipeline), Decimal("0")) * win_rate

    # wykres: wartość ofert per miesiąc (ostatnie 6 miesięcy) wg daty utworzenia
    today = date.today()
    months = []
    for i in range(5, -1, -1):
        y, m = today.year, today.month - i
        while m <= 0:
            m += 12
            y -= 1
        months.append((y, m))
    monthly = []
    for y, m in months:
        ps = [p for p in projects if p.created_at.year == y and p.created_at.month == m]
        monthly.append({"month": f"{y}-{m:02d}", "count": len(ps), "value": total(ps),
                        "accepted": total([p for p in ps if p in accepted])})

    recent = sorted(projects, key=lambda p: p.updated_at, reverse=True)[:8]
    offers = db.scalars(select(Offer).where(Offer.currency == M.REPORT_CURRENCY).options(selectinload(Offer.project))
                        .order_by(Offer.issued_at.desc()).limit(8)).all()
    return {
        "projects_total": len(projects),
        "current_estimates": len(current),
        "sent_offers": len(sent),
        "accepted": len(accepted),
        "rejected": len(rejected),
        "awaiting": len(pipeline),
        "offers_value": offers_value,
        "accepted_value": total(accepted),
        "estimated_revenue": str(est_revenue.quantize(Decimal("0.01"))),
        "estimated_margin": str(est_margin.quantize(Decimal("0.01"))),
        "win_rate_pct": str((win_rate * 100).quantize(Decimal("0.1"))),
        "by_status": by_status,
        "monthly": monthly,
        "currency": M.REPORT_CURRENCY,
        "currencies": [M.REPORT_CURRENCY],
        "excluded_other_currency": excluded,
        "recent_projects": [{"id": p.id, "number": p.number, "name": p.name, "status": p.status,
                             "client_name": p.client.name if p.client else "", "total_net": str(p.total_net),
                             "currency": p.currency, "updated_at": p.updated_at.isoformat()} for p in recent],
        "recent_offers": [{"id": o.id, "number": o.number, "project_id": o.project_id,
                           "project_name": o.project.name, "net": str(o.net), "currency": o.currency,
                           "issued_at": o.issued_at.isoformat(), "kind": o.kind} for o in offers],
        "note": "Szacowany przychód = zaakceptowane + oczekujące × skuteczność ofertowania.",
    }


# ---------- kopia zapasowa ----------


@router.get("/admin/backup")
def backup(user: User = Depends(admin), db: Session = Depends(get_db)):
    """Eksport danych AKTYWNEJ FIRMY do JSON (bez haseł i logo). To NIE jest kopia zapasowa – kopie bazy
    robi operator (python -m app.backup / PITR).

    Etap 3b: wcześniej eksport czytał całe tabele zapytaniem Core (bez filtra firmy), więc administrator
    jednej firmy dostawał dane wszystkich firm. Teraz: dane firmy przez ORM (filtr firmy + RLS), z tabel
    globalnych tylko ta firma, jej członkostwa i konta jej członków (bez skrótów haseł).
    """
    from ..models import Market, Tenant, TenantMember
    from ..tenancy import current_tenant

    tid = current_tenant(db)
    out = {"created_at": datetime.now(timezone.utc).isoformat(), "format": "wyceny-backup-2",
           "tenant_id": str(tid), "tables": {}}
    member_ids = select(TenantMember.user_id).where(TenantMember.tenant_id == tid)
    scoped = {Tenant: Tenant.id == tid, TenantMember: TenantMember.tenant_id == tid, User: User.id.in_(member_ids)}
    mappers = {m.local_table.name: m for m in Base.registry.mappers}
    for table in Base.metadata.sorted_tables:
        if table.name in ("user_sessions", "login_attempts"):
            continue  # sesje i próby logowania (dane bezpieczeństwa) nigdy nie trafiają do eksportu
        cls = mappers[table.name].class_
        q = select(cls)
        if cls in scoped:
            q = q.where(scoped[cls])
        elif not (hasattr(cls, "tenant_id") or cls is Market):
            raise RuntimeError(f"Eksport: tabela {table.name} nie ma reguły zakresu firmy")
        rows = db.execute(q).scalars().all()
        out["tables"][table.name] = [{c.name: jsonable(getattr(r, mappers[table.name].get_property_by_column(c).key))
                                      for c in table.columns if c.name not in ("password_hash", "logo")}
                                     for r in rows]
    audit(db, user, "backup_export", "system")
    db.commit()
    data = json.dumps(out, ensure_ascii=False, indent=1).encode()
    name = f"wyceny-backup-{date.today().isoformat()}.json"
    return StreamingResponse(io.BytesIO(data), media_type="application/json",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/admin/audit")
def audit_log(limit: int = 200, _: User = Depends(admin), db: Session = Depends(get_db)):
    from ..models import AuditLog

    rows = db.execute(select(AuditLog, User.name).outerjoin(User, User.id == AuditLog.user_id)
                      .order_by(AuditLog.ts.desc()).limit(limit)).all()
    return [{"ts": a.ts.isoformat(), "user": n, "action": a.action, "entity": a.entity, "entity_id": a.entity_id,
             "project_id": a.project_id, "detail": a.detail} for a, n in rows]
