"""Zakładanie firm i członkostwa (etap 3, E3-05). Narzędzie operatora i testów; rejestracja – etap 4.

    python -m app.tenants create --name "Firma X" --owner wlasciciel@firma.pl [--examples]
    python -m app.tenants add-member --tenant <uuid> --email osoba@firma.pl --role estimator
    python -m app.tenants list
    python -m app.tenants purge-due [--yes]                          # firmy po 30 dniach karencji (E7-04c)
    python -m app.tenants purge --tenant <uuid> --confirm "Nazwa firmy"  # natychmiast (decyzja operatora)

Usuwanie firmy działa rolą właściciela schematu (MIGRATION_DATABASE_URL) i jest nieodwracalne – poza
kopiami bazy, które wygasają zgodnie z retencją kopii (14 dni, I-2). Szczegóły: app/purge.py.
"""

from __future__ import annotations

import argparse
import sys
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import TENANT_ROLES, Tenant, TenantMember, User
from .tenancy import use_tenant


class TenantError(RuntimeError):
    pass


def create_tenant(db: Session, name: str, owner: User, examples: bool = False) -> Tenant:
    """Nowa firma z własną biblioteką startową bez cen (D-06 a). Przykłady DEMO tylko na życzenie (Q-2)."""
    from .seed import seed_examples, seed_globals, seed_start

    name = (name or "").strip()
    if not name:
        raise TenantError("Podaj nazwę firmy")
    seed_globals(db)
    t = Tenant(name=name)
    db.add(t)
    db.flush()
    db.add(TenantMember(tenant_id=t.id, user_id=owner.id, role="owner"))
    db.flush()
    with use_tenant(db, t.id):
        from .models import TenantModule
        db.add(TenantModule(module="ESTIMATE", active=True))  # Werkora: nowa firma ma Wyceny (jak dotąd)
        seed_start(db)
        if examples:
            seed_examples(db)
        from .models import CompanySettings
        db.scalar(select(CompanySettings)).name = name
        db.flush()
    return t


def add_member(db: Session, tenant_id, user: User, role: str) -> TenantMember:
    if role not in TENANT_ROLES:
        raise TenantError(f"Rola musi być jedną z {TENANT_ROLES}")
    tid = uuid.UUID(str(tenant_id))
    if db.get(Tenant, tid) is None:
        raise TenantError("Nie ma takiej firmy")
    m = db.scalar(select(TenantMember).where(TenantMember.tenant_id == tid, TenantMember.user_id == user.id))
    if m is None:
        m = TenantMember(tenant_id=tid, user_id=user.id, role=role)
        db.add(m)
    else:
        m.role, m.active = role, True
    db.flush()
    return m


def main(argv: list[str] | None = None) -> int:
    from .db import SessionLocal

    ap = argparse.ArgumentParser(prog="python -m app.tenants", description="Firmy i członkostwa")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create")
    c.add_argument("--name", required=True)
    c.add_argument("--owner", required=True, help="e-mail istniejącego konta")
    c.add_argument("--examples", action="store_true")
    m = sub.add_parser("add-member")
    m.add_argument("--tenant", required=True)
    m.add_argument("--email", required=True)
    m.add_argument("--role", required=True, choices=TENANT_ROLES)
    sub.add_parser("list")
    pd = sub.add_parser("purge-due", help="usuń firmy, których okres karencji minął")
    pd.add_argument("--yes", action="store_true", help="bez tego tylko lista")
    pg = sub.add_parser("purge", help="usuń firmę natychmiast")
    pg.add_argument("--tenant", required=True)
    pg.add_argument("--confirm", required=True, help="dokładna nazwa firmy")
    a = ap.parse_args(argv)
    if a.cmd in ("purge-due", "purge"):
        return _purge_cmd(a)
    db = SessionLocal()
    try:
        if a.cmd == "list":
            for t in db.scalars(select(Tenant).order_by(Tenant.created_at)):
                n = len(db.scalars(select(TenantMember).where(TenantMember.tenant_id == t.id)).all())
                print(f"{t.id}  {t.name}  ({t.status}, członków: {n})")
            return 0
        u = db.scalar(select(User).where(User.email == (a.owner if a.cmd == "create" else a.email).lower()))
        if u is None:
            raise TenantError("Nie ma konta o tym adresie")
        if a.cmd == "create":
            t = create_tenant(db, a.name, u, a.examples)
            print(f"Utworzono firmę {t.name}: {t.id}")
        else:
            add_member(db, a.tenant, u, a.role)
            print("Dodano członkostwo")
        db.commit()
        return 0
    except TenantError as e:
        print(f"BŁĄD: {e}", file=sys.stderr)
        return 2
    finally:
        db.close()


def _purge_cmd(a) -> int:
    from .db import SessionLocal
    from .purge import due_for_deletion, purge_tenant

    if a.cmd == "purge":
        with SessionLocal() as db:
            t = db.get(Tenant, uuid.UUID(a.tenant))
            if t is None or t.name.strip() != a.confirm.strip():
                print("BŁĄD: nie ma firmy o tym identyfikatorze i nazwie", file=sys.stderr)
                return 2
        targets = [(a.tenant, a.confirm, None)]
    else:
        targets = due_for_deletion()
        if not targets:
            print("Brak firm do usunięcia.")
            return 0
        for tid, name, req in targets:
            print(f"{tid}  {name}  (wniosek {req:%Y-%m-%d})")
        if not a.yes:
            print("Bez --yes nic nie usunięto.")
            return 0
    for tid, name, _ in targets:
        r = purge_tenant(tid)
        print(f"Usunięto firmę {name}: wierszy {sum(r['rows'].values())}, plików {r['files_deleted']}, "
              f"kont zanonimizowanych {r['accounts_anonymized']}"
              + (f"; NIE usunięto plików: {len(r['files_failed'])} (sprawdź magazyn)" if r["files_failed"] else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
