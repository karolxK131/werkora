"""Pierwsze uruchomienie: firma, ustawienia, słowniki globalne i konto szefa (OWNER).

    python -m app.setup --company "Nazwa firmy" --owner-email szef@firma.pl --owner-name "Jan Kowalski"

Hasło startowe jest losowe, wypisywane raz (lub zapisywane do pliku --password-file poza repozytorium);
przy pierwszym logowaniu program wymusza jego zmianę. Polecenie jest idempotentne dla słowników
(waluty, święta) i odmawia utworzenia drugiej firmy (ADR-02: jedna firma).
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from sqlalchemy import func, select

from . import models  # noqa: F401  – rejestr wszystkich modeli (relacje między modułami)


def ensure_globals(db) -> None:
    from .currency.seed import ensure_currencies
    from .org.holidays import ensure_holidays

    ensure_currencies(db)
    y = date.today().year
    ensure_holidays(db, range(y - 2, y + 11))


def default_schedule(company_id: int):
    """Harmonogram startowy: pn–pt 7:00–15:00 (8 h z 15-minutową przerwą wliczaną do czasu pracy)."""
    from datetime import time

    from .org.models import WorkSchedule, WorkScheduleDay

    days = [WorkScheduleDay(day_index=i, is_working=i < 5, start_time=time(7) if i < 5 else None,
                            end_time=time(15) if i < 5 else None, break_min=0) for i in range(7)]
    return WorkSchedule(company_id=company_id, name="Pn–Pt 7:00–15:00", daily_norm_min=480, days=days)


def create_company(db, name: str, owner_email: str, owner_name: str, password: str | None = None):
    from .core.audit import audit
    from .core.security import generate_password, hash_password, password_problem
    from .identity.models import User
    from .org.models import Company, CompanySettings

    if db.scalar(select(func.count()).select_from(Company)):
        raise SystemExit("Firma już istnieje – ta wersja obsługuje jedną firmę.")
    pw = password or generate_password()
    if problem := password_problem(pw, owner_email):
        raise SystemExit(f"Hasło odrzucone: {problem}")
    c = Company(name=name)
    db.add(c)
    db.flush()
    db.add(CompanySettings(company_id=c.id))
    db.add(default_schedule(c.id))
    from .leave.seed import ensure_leave_types

    ensure_leave_types(db, c.id)
    u = User(company_id=c.id, email=owner_email.strip().lower(), name=owner_name, role="OWNER",
             password_hash=hash_password(pw), must_change_password=True)
    db.add(u)
    db.flush()
    audit(db, u, "setup", "company", c.id)
    return c, u, pw


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.setup")
    ap.add_argument("--company", required=True)
    ap.add_argument("--owner-email", required=True)
    ap.add_argument("--owner-name", required=True)
    ap.add_argument("--password-file", help="zapisz hasło startowe do pliku zamiast wypisywać")
    a = ap.parse_args(argv)

    from .core.db import SessionLocal

    with SessionLocal() as db:
        ensure_globals(db)
        _, u, pw = create_company(db, a.company, a.owner_email, a.owner_name)
        db.commit()
    if a.password_file:
        Path(a.password_file).write_text(pw + "\n", encoding="utf-8")
        print(f"Konto szefa {u.email} utworzone. Hasło startowe zapisane w {a.password_file}.")
    else:
        print(f"Konto szefa {u.email} utworzone. Hasło startowe (pokazywane raz): {pw}")
    print("Przy pierwszym logowaniu program wymusi zmianę hasła.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
