"""Werkora (wspólna baza, faza 3): zlecenia i klienci z Wycen widziani z Czasu pracy.

Zleceniem jest projekt Wycen (``public.projects``) – ten sam klucz co w raportach z budowy. Czas pracy czyta
go bezpośrednio z bazy (bez kopiowania): tylko w instalacji Werkora (``DATABASE_SCHEMA`` ustawiony, tabela
Wycen dostępna dla roli). Zapytania filtrują po firmie Werkory (``companies.tenant_id``); polityki RLS Wycen
na ``app.tenant_id`` są drugą, niezależną warstwą. Klucz obcy między schematami celowo nie istnieje –
Czas pracy działa też samodzielnie, a zlecenie usunięte w Wycenach zostaje tylko numerem w projekcie.
"""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.config import settings
from ..org.models import Company

_COLUMNS = """p.id, p.number, p.name, p.variant_name, p.status, p.investment_address,
              c.id AS client_id, c.name AS client_name"""
_FROM = """FROM public.projects p LEFT JOIN public.clients c ON c.id = p.client_id AND c.tenant_id = p.tenant_id
           WHERE p.tenant_id = :t AND p.deleted_at IS NULL"""


def enabled(db: Session) -> bool:
    """Wspólna baza Werkory: Czas pracy w schemacie obok Wycen i prawo odczytu zleceń."""
    if not settings.db_schema:
        return False
    return bool(db.execute(text(
        "SELECT to_regclass('public.projects') IS NOT NULL AND to_regclass('public.clients') IS NOT NULL "
        "AND has_table_privilege('public.projects', 'SELECT') AND has_table_privilege('public.clients', 'SELECT')"
    )).scalar())


def _tenant(db: Session, company_id: int):
    return db.get(Company, company_id).tenant_id


def _row(r) -> dict:
    name = r.name + (f" – {r.variant_name}" if r.variant_name else "")
    return {"id": r.id, "number": r.number, "name": name, "status": r.status,
            "address": r.investment_address or None, "client_id": r.client_id, "client_name": r.client_name}


def list_jobs(db: Session, company_id: int, q: str | None = None, limit: int = 200) -> list[dict]:
    tenant = _tenant(db, company_id)
    if tenant is None or not enabled(db):
        return []
    where, params = "", {"t": tenant, "limit": limit}
    if q:
        where = " AND (p.name ILIKE :q OR p.number ILIKE :q OR c.name ILIKE :q)"
        params["q"] = f"%{q.replace('%', '').replace('_', '')}%"
    rows = db.execute(text(f"SELECT {_COLUMNS} {_FROM}{where} ORDER BY p.updated_at DESC, p.id DESC LIMIT :limit"),
                      params).all()
    return [_row(r) for r in rows]


def get_job(db: Session, company_id: int, job_id: int) -> dict | None:
    tenant = _tenant(db, company_id)
    if tenant is None or not enabled(db):
        return None
    r = db.execute(text(f"SELECT {_COLUMNS} {_FROM} AND p.id = :id"), {"t": tenant, "id": job_id}).first()
    return _row(r) if r else None


def jobs_by_id(db: Session, company_id: int, ids: list[int]) -> dict[int, dict]:
    ids = [i for i in ids if i is not None]
    tenant = _tenant(db, company_id) if ids else None
    if tenant is None or not enabled(db):
        return {}
    rows = db.execute(text(f"SELECT {_COLUMNS} {_FROM} AND p.id = ANY(:ids)"), {"t": tenant, "ids": ids}).all()
    return {r.id: _row(r) for r in rows}


def apply_job(db: Session, company_id: int, data: dict) -> None:
    """Projekt powiązany ze zleceniem: sprawdza zlecenie i uzupełnia puste pola (klient, adres, numer)."""
    job_id = data.get("estimate_project_id")
    if job_id is None:
        return
    job = get_job(db, company_id, job_id)
    if job is None:
        raise HTTPException(422, "Nie znaleziono zlecenia w Wycenach")
    data["client_name"] = data.get("client_name") or job["client_name"]
    data["location"] = data.get("location") or (job["address"] or "")[:200] or None
    data["number"] = data.get("number") or (job["number"] or "")[:40] or None
