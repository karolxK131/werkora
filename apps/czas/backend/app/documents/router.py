"""Trasy dokumentów pracownika (po MVP)."""

from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field, ValidationError, model_validator
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..core.security import require
from ..core.validation import polish
from ..files import storage
from ..identity.models import User
from . import service
from .models import CATEGORIES

router = APIRouter(prefix="/api/v1", tags=["dokumenty pracownika"])
AUTH = require("authenticated")
CategoryPattern = "^(" + "|".join(CATEGORIES) + ")$"


class DocumentIn(BaseModel):
    category: str = Field(pattern=CategoryPattern)
    title: str = Field(min_length=1, max_length=200)
    issued_on: date | None = None
    valid_until: date | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _clean(self):
        self.title = self.title.strip()
        if not self.title:
            raise ValueError("Podaj nazwę dokumentu")
        self.notes = (self.notes or "").strip() or None
        if self.issued_on and self.valid_until and self.valid_until < self.issued_on:
            raise ValueError("Data ważności nie może być wcześniejsza niż data wystawienia")
        return self


class DocumentOut(BaseModel):
    id: int
    employee_id: int
    employee_name: str | None
    category: str
    category_label: str
    title: str
    issued_on: date | None
    valid_until: date | None
    notes: str | None
    validity: str | None
    has_file: bool
    file_name: str | None
    file_size: int | None
    content_type: str | None
    created_at: datetime
    can_edit: bool


class CategoryOut(BaseModel):
    code: str
    label: str
    confidential: bool


def _discard_after_commit(db: Session, key: str | None) -> None:
    db.commit()
    if key:
        storage.discard(key)


@router.get("/documents/categories", response_model=list[CategoryOut])
def categories(user: User = Depends(AUTH)):
    return [{"code": c, "label": label, "confidential": c in service.CONFIDENTIAL}
            for c, label in CATEGORIES.items() if service.can_see_category(user, c)]


@router.get("/employees/{employee_id}/documents", response_model=list[DocumentOut])
def employee_documents(employee_id: int, user: User = Depends(require("documents.manage")),
                       db: Session = Depends(get_db)):
    return service.list_for(db, user, employee_id)


@router.post("/employees/{employee_id}/documents", response_model=DocumentOut, status_code=201)
def add_document(employee_id: int, category: str = Form(), title: str = Form(),
                 issued_on: date | None = Form(default=None), valid_until: date | None = Form(default=None),
                 notes: str | None = Form(default=None), file: UploadFile | None = File(default=None),
                 user: User = Depends(require("documents.manage")), db: Session = Depends(get_db)):
    """Formularz multipart: dane dokumentu i opcjonalnie plik (DP4)."""
    try:
        data = DocumentIn(category=category, title=title, issued_on=issued_on, valid_until=valid_until, notes=notes)
    except ValidationError as e:
        raise HTTPException(422, polish(e) or "Błędne dane dokumentu") from None
    upload = file if file is not None and file.filename else None
    doc = service.create(db, user, employee_id, data.model_dump(), upload)
    db.commit()
    db.refresh(doc)
    return service.out(doc, user)


@router.put("/documents/{doc_id}", response_model=DocumentOut)
def update_document(doc_id: int, body: DocumentIn, user: User = Depends(require("documents.manage")),
                    db: Session = Depends(get_db)):
    doc = service.get(db, user, doc_id)
    service.update(db, user, doc, body.model_dump())
    db.commit()
    return service.out(doc, user)


@router.post("/documents/{doc_id}/file", response_model=DocumentOut)
def replace_file(doc_id: int, file: UploadFile = File(), user: User = Depends(require("documents.manage")),
                 db: Session = Depends(get_db)):
    doc = service.get(db, user, doc_id)
    _discard_after_commit(db, service.attach(db, user, doc, file))
    db.refresh(doc)
    return service.out(doc, user)


@router.delete("/documents/{doc_id}", status_code=204)
def delete_document(doc_id: int, user: User = Depends(require("documents.manage")), db: Session = Depends(get_db)):
    doc = service.get(db, user, doc_id)
    _discard_after_commit(db, service.delete(db, user, doc))
    return Response(status_code=204)


@router.get("/documents/{doc_id}/download")
def download(doc_id: int, user: User = Depends(AUTH), db: Session = Depends(get_db)):
    """Pobranie pliku: kadry (bez umów, chyba że szef) albo sam pracownik. Wpis w dzienniku (DP6)."""
    doc = service.get(db, user, doc_id)
    if doc.file is None:
        raise HTTPException(404, "Ten dokument nie ma pliku")
    service.downloaded(db, user, doc)
    db.commit()
    return storage.download(doc.file)


@router.get("/documents/expiring", response_model=list[DocumentOut])
def expiring(days: int = Query(default=service.WARN_DAYS, ge=0, le=365),
             user: User = Depends(require("documents.deadlines")), db: Session = Depends(get_db)):
    """Terminy ważności: po terminie i kończące się w ciągu `days` dni (DP3); kierownik – badania i BHP zespołu."""
    return service.expiring(db, user, days)


@router.get("/me/documents", response_model=list[DocumentOut])
def my_documents(user: User = Depends(AUTH), db: Session = Depends(get_db)):
    return service.own(db, user)
