"""Dokumenty pracownika (po MVP). Założenia DP1–DP7 (docs/ZALOZENIA_EWIDENCJI.md).

DP1  Dokumenty prowadzą kadry: szef, administrator, księgowość (uprawnienie documents.manage).
DP2  Umowy i aneksy zawierają wynagrodzenie, więc widzi je i dodaje tylko szef (D-06). Pracownik widzi
     wszystkie swoje dokumenty (także umowy), bez możliwości zmian. Kierownik (decyzja Karola 2026-12-07)
     widzi tylko terminy badań lekarskich i szkoleń BHP swojego zespołu – bez plików i bez kartoteki dokumentów.
DP3  Termin ważności: przypomnienie 30 dni przed końcem i po terminie, liczone z najnowszego dokumentu
     danego rodzaju (badania, BHP) albo o tym samym tytule (uprawnienia, certyfikaty, inne); tylko dla
     osób, które nadal współpracują z firmą.
DP4  Wpis może nie mieć pliku (np. samo zaświadczenie w papierowej teczce). Plik można dodać później.
DP5  Pliki: PDF, JPG, PNG, DOCX, XLSX, najwyżej 10 MB (MAX_UPLOAD_MB), sprawdzane po zawartości.
DP6  Dodanie, zmiana, usunięcie i każde pobranie pliku zapisują się w dzienniku zdarzeń.
DP7  Usunięcie dokumentu usuwa też plik z serwera (pozostaje w kopiach zapasowych z wcześniejszych dni).
"""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import HTTPException, UploadFile
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..core.audit import audit
from ..core.permissions import allowed
from ..employees.models import Employee
from ..employees.service import employee_scope, today
from ..files import storage
from ..identity.models import User
from .models import CATEGORIES, CONFIDENTIAL, EmployeeDocument

WARN_DAYS = 30
BY_CATEGORY = ("medical", "bhp")          # DP3: grupowanie po rodzaju; pozostałe po tytule
MANAGER_CATEGORIES = ("medical", "bhp")   # DP2: co z terminów widzi kierownik


def can_manage(user: User) -> bool:
    return allowed(user.role, "documents.manage")


def can_see_category(user: User, category: str) -> bool:
    return category not in CONFIDENTIAL or allowed(user.role, "pay.view")


def _employee(db: Session, user: User, employee_id: int) -> Employee:
    e = db.get(Employee, employee_id)
    if e is None or e.company_id != user.company_id:
        raise HTTPException(404, "Nie znaleziono pracownika")
    return e


def _status(valid_until: date | None, d: date) -> str | None:
    if valid_until is None:
        return None
    if valid_until < d:
        return "expired"
    return "expiring" if valid_until <= d + timedelta(days=WARN_DAYS) else "valid"


def out(doc: EmployeeDocument, user: User, d: date | None = None, employee_name: str | None = None) -> dict:
    d = d or today()
    return {"id": doc.id, "employee_id": doc.employee_id, "employee_name": employee_name,
            "category": doc.category, "category_label": CATEGORIES[doc.category], "title": doc.title,
            "issued_on": doc.issued_on, "valid_until": doc.valid_until, "notes": doc.notes,
            "validity": _status(doc.valid_until, d), "has_file": doc.file is not None,
            **(storage.file_out(doc.file) if doc.file else {"file_name": None, "file_size": None,
                                                              "content_type": None}),
            "created_at": doc.created_at, "can_edit": can_manage(user) and can_see_category(user, doc.category)}


def _visible(user: User, stmt):
    if not allowed(user.role, "pay.view"):
        stmt = stmt.where(EmployeeDocument.category.not_in(CONFIDENTIAL))
    return stmt


def list_for(db: Session, user: User, employee_id: int) -> list[dict]:
    e = _employee(db, user, employee_id)
    stmt = _visible(user, select(EmployeeDocument).where(EmployeeDocument.company_id == user.company_id,
                                                         EmployeeDocument.employee_id == e.id))
    rows = db.scalars(stmt.order_by(EmployeeDocument.category, EmployeeDocument.valid_until.desc().nulls_last(),
                                    EmployeeDocument.id.desc()))
    return [out(x, user) for x in rows]


def own(db: Session, user: User) -> list[dict]:
    if not user.employee_id:
        return []
    rows = db.scalars(select(EmployeeDocument).where(EmployeeDocument.company_id == user.company_id,
                                                     EmployeeDocument.employee_id == user.employee_id)
                      .order_by(EmployeeDocument.category, EmployeeDocument.id.desc()))
    return [{**out(x, user), "can_edit": False} for x in rows]


def get(db: Session, user: User, doc_id: int) -> EmployeeDocument:
    """Dokument widoczny dla użytkownika; inaczej 404 (nie ujawniamy, że istnieje)."""
    doc = db.get(EmployeeDocument, doc_id)
    if doc is None or doc.company_id != user.company_id:
        raise HTTPException(404, "Nie znaleziono dokumentu")
    own_doc = bool(user.employee_id) and doc.employee_id == user.employee_id
    if not own_doc and not (can_manage(user) and can_see_category(user, doc.category)):
        raise HTTPException(404, "Nie znaleziono dokumentu")
    return doc


def _check_write(user: User, category: str) -> None:
    if not can_manage(user):
        raise HTTPException(403, "Dokumenty prowadzą kadry")
    if not can_see_category(user, category):
        raise HTTPException(403, "Umowy i aneksy dodaje tylko szef")


def create(db: Session, user: User, employee_id: int, data: dict, upload: UploadFile | None) -> EmployeeDocument:
    _check_write(user, data["category"])
    e = _employee(db, user, employee_id)
    f = storage.save(db, user, upload) if upload is not None else None
    doc = EmployeeDocument(company_id=user.company_id, employee_id=e.id, created_by=user.id,
                           file_id=f.id if f else None, **data)
    db.add(doc)
    db.flush()
    audit(db, user, "create", "employee_document", doc.id, employee_id=e.id, category=doc.category,
          title=doc.title, file=f.original_name if f else None)
    return doc


def update(db: Session, user: User, doc: EmployeeDocument, data: dict) -> None:
    _check_write(user, doc.category)
    _check_write(user, data["category"])
    changes = {k: [str(getattr(doc, k)), str(v)] for k, v in data.items() if getattr(doc, k) != v}
    for k, v in data.items():
        setattr(doc, k, v)
    if changes:
        audit(db, user, "update", "employee_document", doc.id, **changes)


def attach(db: Session, user: User, doc: EmployeeDocument, upload: UploadFile) -> str | None:
    """Dodaje albo podmienia plik. Zwraca klucz starego pliku do usunięcia po commit."""
    _check_write(user, doc.category)
    old = doc.file
    f = storage.save(db, user, upload)
    doc.file_id = f.id
    db.flush()
    db.refresh(doc)
    audit(db, user, "attach", "employee_document", doc.id, file=f.original_name)
    if old is None:
        return None
    key = old.storage_key
    storage.remove(db, old)
    return key


def delete(db: Session, user: User, doc: EmployeeDocument) -> str | None:
    _check_write(user, doc.category)
    key = doc.file.storage_key if doc.file else None
    audit(db, user, "delete", "employee_document", doc.id, employee_id=doc.employee_id, category=doc.category,
          title=doc.title)
    f = doc.file
    db.delete(doc)
    db.flush()
    if f is not None:
        storage.remove(db, f)
    return key


def downloaded(db: Session, user: User, doc: EmployeeDocument) -> None:
    audit(db, user, "download", "employee_document", doc.id, employee_id=doc.employee_id)


# ---------------- terminy ważności ----------------


def _current(rows: list[tuple[EmployeeDocument, Employee]]) -> list[tuple[EmployeeDocument, Employee]]:
    """DP3: tylko najnowszy dokument z grupy (rodzaj albo tytuł) liczy się do przypomnień."""
    best: dict[tuple, tuple[EmployeeDocument, Employee]] = {}
    for doc, e in rows:
        key = (doc.employee_id, doc.category, None if doc.category in BY_CATEGORY else doc.title.strip().lower())
        cur = best.get(key)
        if cur is None or (doc.valid_until or date.min) > (cur[0].valid_until or date.min):
            best[key] = (doc, e)
    return list(best.values())


def expiring(db: Session, user: User, days: int = WARN_DAYS, employee_id: int | None = None) -> list[dict]:
    """Dokumenty po terminie albo z terminem w ciągu `days` dni (aktualne z grupy, aktywni pracownicy)."""
    d = today()
    stmt = (select(EmployeeDocument, Employee).join(Employee, Employee.id == EmployeeDocument.employee_id)
            .where(EmployeeDocument.company_id == user.company_id, EmployeeDocument.valid_until.is_not(None),
                   or_(Employee.cooperation_end.is_(None), Employee.cooperation_end >= d),
                   Employee.archived_at.is_(None)))
    if employee_id is not None:
        stmt = stmt.where(EmployeeDocument.employee_id == employee_id)
    elif can_manage(user):
        stmt = _visible(user, stmt)
    else:                                   # kierownik: zespół, tylko badania i BHP (DP2)
        scope = employee_scope(db, user) or set()
        scope.discard(user.employee_id)
        stmt = stmt.where(EmployeeDocument.employee_id.in_(scope or {-1}),
                          EmployeeDocument.category.in_(MANAGER_CATEGORIES))
    rows = _current(list(db.execute(stmt).all()))
    limit = d + timedelta(days=days)
    hits = sorted(((doc, e) for doc, e in rows if doc.valid_until <= limit), key=lambda r: r[0].valid_until)
    rows = [out(doc, user, d, e.full_name) for doc, e in hits]
    if employee_id is None and not can_manage(user):
        for r in rows:                      # kierownik nie dostaje danych pliku ani uwag
            r.update(notes=None, has_file=False, file_name=None, file_size=None, content_type=None, can_edit=False)
    return rows
