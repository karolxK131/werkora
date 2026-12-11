"""Dokumenty w magazynie plików (etap 5, E5-01).

Zapis: plik trafia do magazynu PRZED zatwierdzeniem transakcji, wiersz ``documents`` w tej samej transakcji
co obiekt, do którego należy (np. oferta). Awaria po zapisie pliku, a przed zatwierdzeniem zostawia plik
bez wiersza („sierotę”) – wykrywa go ``python -m app.documents check``; odwrotna sytuacja (wiersz bez pliku)
nie może powstać.

Odczyt: zawsze ze sprawdzeniem SHA-256 – plik zmieniony lub uszkodzony w magazynie nie zostanie po cichu
wydany jako oryginał.
"""

from __future__ import annotations

import logging
import uuid

from sqlalchemy.orm import Session

from ..models import Document
from ..storage import StorageError, get_storage, sha256_bytes
from ..tenancy import current_tenant

log = logging.getLogger("wyceny.documents")

EXT = {"application/pdf": "pdf"}


class DocumentIntegrityError(RuntimeError):
    pass


def store(db: Session, *, kind: str, data: bytes, mime: str, filename: str = "", user_id: int | None = None,
          meta: dict | None = None) -> Document:
    tenant_id = current_tenant(db)
    if tenant_id is None:
        raise RuntimeError("Zapis dokumentu wymaga aktywnej firmy")
    key = f"{tenant_id}/{kind}/{uuid.uuid4().hex}.{EXT.get(mime, 'bin')}"
    get_storage().put(key, data)
    doc = Document(kind=kind, storage_key=key, sha256=sha256_bytes(data), size=len(data), mime=mime,
                   filename=filename[:200], created_by=user_id, meta=meta or {})
    db.add(doc)
    db.flush()
    return doc


def read(doc: Document) -> bytes:
    try:
        data = get_storage().get(doc.storage_key)
    except StorageError as e:
        log.error("dokument %s: %s", doc.id, e)
        raise DocumentIntegrityError(f"Brak pliku dokumentu nr {doc.id} w magazynie") from e
    if sha256_bytes(data) != doc.sha256 or len(data) != doc.size:
        log.error("dokument %s: suma SHA-256 niezgodna z zapisaną", doc.id)
        raise DocumentIntegrityError(f"Plik dokumentu nr {doc.id} jest uszkodzony lub zmieniony (SHA-256 niezgodny)")
    return data
