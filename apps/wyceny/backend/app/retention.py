"""Okresy przechowywania danych (etap 7a, E7-04e, decyzje J-3 i J-5).

    python -m app.retention            # usuwa dane po okresie przechowywania
    python -m app.retention --dry-run  # tylko liczby, nic nie usuwa

Uruchamiane codziennie przez kontener ``ops`` (deploy/compose.prod.yml); lokalnie (Windows) – ręcznie lub
z harmonogramu zadań. Działa rolą właściciela schematu (app/purge.py) – część danych jest niezmienna dla
aplikacji.

| Dane | Okres | Podstawa |
|---|---|---|
| sesje logowania (wygasłe) | 30 dni po wygaśnięciu | J-5 |
| nieudane próby logowania | 1 dzień | J-5 (jak od 4a) |
| dziennik zdarzeń (wszystkie firmy i zdarzenia kont) | 24 miesiące | J-5, ASVS 16 |
| oferty, ich PDF i zatwierdzone wersje klientów zanonimizowanych | ``offer_retention_years`` od wystawienia (domyślnie 6 lat) | J-3 |
| kosz projektów | bez automatycznego usuwania | J-5 („nie usuwamy danych bez zgody”) |

Firmy po okresie karencji (J-4) są tylko zgłaszane w logu – usuwa je operator (python -m app.tenants purge-due).
"""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select

log = logging.getLogger("wyceny.retention")

SESSION_DAYS = 30
LOGIN_ATTEMPT_DAYS = 1
AUDIT_MONTHS = 24


class _DryRun(Exception):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


def run(dry_run: bool = False, now: datetime | None = None, engine=None) -> dict:
    from .models import (AuditLog, Client, CompanySettings, Document, LoginAttempt, Offer, Project, ProjectVersion,
                         Tenant, UserSession)
    from .purge import delete_files, due_for_deletion, purge_connection, set_conn_tenant

    now = now or _now()
    t_sess, t_att, t_audit = UserSession.__table__, LoginAttempt.__table__, AuditLog.__table__
    t_cl, t_cs, t_doc, t_off = Client.__table__, CompanySettings.__table__, Document.__table__, Offer.__table__
    t_prj, t_ver, t_ten = Project.__table__, ProjectVersion.__table__, Tenant.__table__
    out = {"sessions": 0, "login_attempts": 0, "audit_log": 0, "offers": 0, "documents": 0, "versions": 0,
           "files_deleted": 0, "tenants_due": []}
    files: list[str] = []
    try:
        with purge_connection(engine) as conn:
            out["sessions"] = conn.execute(delete(t_sess).where(
                t_sess.c.expires_at < now - timedelta(days=SESSION_DAYS))).rowcount or 0
            out["login_attempts"] = conn.execute(delete(t_att).where(
                t_att.c.ts < now - timedelta(days=LOGIN_ATTEMPT_DAYS))).rowcount or 0
            audit_cut = now - timedelta(days=round(AUDIT_MONTHS * 30.44))
            tenant_ids = list(conn.execute(select(t_ten.c.id)).scalars())
            for tid in [None, *tenant_ids]:
                set_conn_tenant(conn, tid)
                cond = t_audit.c.tenant_id.is_(None) if tid is None else t_audit.c.tenant_id == tid
                out["audit_log"] += conn.execute(delete(t_audit).where(cond, t_audit.c.ts < audit_cut)).rowcount or 0
                if tid is None:
                    continue
                years = conn.execute(select(t_cs.c.offer_retention_years).where(t_cs.c.tenant_id == tid)).scalar() or 6
                cut = now - timedelta(days=round(years * 365.25))
                anon = select(t_cl.c.id).where(t_cl.c.tenant_id == tid, t_cl.c.anonymized_at.is_not(None))
                pids = select(t_prj.c.id).where(t_prj.c.tenant_id == tid, t_prj.c.client_id.in_(anon))
                old = conn.execute(select(t_off.c.id, t_off.c.version_id, t_off.c.document_id,
                                          t_off.c.breakdown_document_id).where(
                    t_off.c.tenant_id == tid, t_off.c.project_id.in_(pids), t_off.c.issued_at < cut)).all()
                if not old:
                    continue
                doc_ids = {d for r in old for d in (r.document_id, r.breakdown_document_id) if d}
                ver_ids = {r.version_id for r in old}
                files += list(conn.execute(select(t_doc.c.storage_key).where(t_doc.c.id.in_(doc_ids))).scalars())
                out["offers"] += conn.execute(delete(t_off).where(t_off.c.id.in_([r.id for r in old]))).rowcount or 0
                out["documents"] += conn.execute(delete(t_doc).where(t_doc.c.id.in_(doc_ids))).rowcount or 0
                still = set(conn.execute(select(t_off.c.version_id).where(t_off.c.version_id.in_(ver_ids))).scalars())
                gone = ver_ids - still
                if gone:
                    out["versions"] += conn.execute(delete(t_ver).where(t_ver.c.id.in_(gone))).rowcount or 0
            set_conn_tenant(conn, None)
            if dry_run:
                raise _DryRun
    except _DryRun:
        pass
    if not dry_run and files:
        out["files_deleted"] = len(files) - len(delete_files(files))
    out["tenants_due"] = [f"{name} ({tid})" for tid, name, _ in due_for_deletion(engine)]
    if out["tenants_due"]:
        log.warning("Firmy po okresie karencji czekają na usunięcie (python -m app.tenants purge-due): %s",
                    ", ".join(out["tenants_due"]))
    log.info("Retencja%s: %s", " (próba)" if dry_run else "", {k: v for k, v in out.items() if k != "tenants_due"})
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.retention", description="Usuwanie danych po okresie przechowywania")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    r = run(dry_run=a.dry_run)
    label = "Do usunięcia (próba, nic nie usunięto)" if a.dry_run else "Usunięto"
    print(f"{label}: sesje {r['sessions']}, próby logowania {r['login_attempts']}, wpisy dziennika {r['audit_log']}, "
          f"oferty {r['offers']}, dokumenty {r['documents']}, wersje {r['versions']}, pliki {r['files_deleted']}")
    if r["tenants_due"]:
        print("Firmy czekające na usunięcie: " + ", ".join(r["tenants_due"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
