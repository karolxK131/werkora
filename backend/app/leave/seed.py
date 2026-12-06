"""Słownik startowy rodzajów urlopów i nieobecności (limity to dane, nie stałe w kodzie – R-10)."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import LeaveType

# code, nazwa, umowy, wymiar, zużywa, limit dni, akceptacja, dokument, tylko kadry, dzień w karcie, płatny
DEFAULT_TYPES = [
    ("WYPOCZYNKOWY", "Urlop wypoczynkowy", ["UOP"], True, None, None, True, False, False, "leave", True),
    ("NA_ZADANIE", "Urlop na żądanie", ["UOP"], False, "WYPOCZYNKOWY", "4", True, False, False, "leave", True),
    ("OKOLICZNOSCIOWY", "Urlop okolicznościowy", ["UOP"], False, None, None, True, True, False, "leave", True),
    ("OPIEKA_188", "Opieka nad dzieckiem (art. 188)", ["UOP"], False, None, "2", True, False, False, "leave", True),
    ("OPIEKUNCZY", "Urlop opiekuńczy (art. 173¹)", ["UOP"], False, None, "5", True, False, False, "leave", False),
    ("SILA_WYZSZA", "Zwolnienie – siła wyższa (art. 148¹)", ["UOP"], False, None, "2", True, False, False,
     "leave", True),
    ("BEZPLATNY", "Urlop bezpłatny", ["UOP"], False, None, None, True, False, False, "leave", False),
    ("WOLNE_UMOWNE", "Dni wolne wg umowy", ["UZ"], True, None, None, True, False, False, "leave", False),
    ("CHOROBA", "Choroba (L4)", ["UOP", "UZ"], False, None, None, False, True, True, "sick", True),
    ("NIEOBECNOSC_USP", "Nieobecność usprawiedliwiona", ["UOP", "UZ"], False, None, None, False, False, True,
     "absence_excused", False),
    ("NIEOBECNOSC_NIEUSP", "Nieobecność nieusprawiedliwiona", ["UOP"], False, None, None, False, False, True,
     "absence_unexcused", False),
]


def ensure_leave_types(db: Session, company_id: int) -> None:
    existing = set(db.scalars(select(LeaveType.code).where(LeaveType.company_id == company_id)))
    for i, (code, name, applies, ent, consumes, limit, approval, doc, staff, day_type, paid) in enumerate(
            DEFAULT_TYPES):
        if code not in existing:
            db.add(LeaveType(company_id=company_id, code=code, name=name, applies_to=applies, has_entitlement=ent,
                             consumes_type_code=consumes, annual_limit_days=Decimal(limit) if limit else None,
                             requires_approval=approval, requires_document=doc, staff_only=staff,
                             timesheet_day_type=day_type, paid=paid, sort_order=i))
    db.flush()
