"""Zakładanie firm i członkostwa (etap 3, E3-05). Narzędzie operatora i testów; rejestracja – etap 4.

    python -m app.tenants create --name "Firma X" --owner wlasciciel@firma.pl [--examples]
    python -m app.tenants add-member --tenant <uuid> --email osoba@firma.pl --role estimator
    python -m app.tenants list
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
    a = ap.parse_args(argv)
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


if __name__ == "__main__":
    raise SystemExit(main())
