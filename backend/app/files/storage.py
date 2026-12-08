"""Magazyn plików na dysku serwera (katalog FILES_DIR, w produkcji wolumin Dockera objęty kopią).

Zasady bezpieczeństwa (założenia DP5–DP6):
- dozwolone tylko PDF, JPG, PNG, DOCX, XLSX; typ sprawdzany po zawartości (sygnatura), nie po nazwie;
- limit rozmiaru MAX_UPLOAD_MB (domyślnie 10 MB);
- plik na dysku ma losową nazwę (nazwa użytkownika tylko w bazie), katalogi wg firmy;
- pobieranie zawsze jako załącznik (Content-Disposition: attachment) z typem z białej listy.
"""

from __future__ import annotations

import hashlib
import os
import secrets
import unicodedata
from pathlib import Path
from urllib.parse import quote

from fastapi import HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ..core.config import settings
from ..identity.models import User
from .models import StoredFile

TYPES = {
    "pdf": ("application/pdf", (b"%PDF-",)),
    "jpg": ("image/jpeg", (b"\xff\xd8\xff",)),
    "jpeg": ("image/jpeg", (b"\xff\xd8\xff",)),
    "png": ("image/png", (b"\x89PNG\r\n\x1a\n",)),
    "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", (b"PK\x03\x04",)),
    "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", (b"PK\x03\x04",)),
}
ALLOWED_LABEL = "PDF, JPG, PNG, DOCX, XLSX"


def _path(key: str) -> Path:
    return settings.files_dir / key


def clean_name(name: str | None) -> str:
    name = unicodedata.normalize("NFC", os.path.basename((name or "").replace("\\", "/"))).strip()
    name = "".join(ch for ch in name if ch.isprintable() and ch not in '<>:"/\\|?*')
    return (name or "plik")[:200]


def save(db: Session, user: User, upload: UploadFile) -> StoredFile:
    name = clean_name(upload.filename)
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in TYPES:
        raise HTTPException(422, f"Niedozwolony typ pliku. Dozwolone: {ALLOWED_LABEL}")
    limit = settings.max_upload_mb * 1024 * 1024
    data = upload.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"Plik jest za duży (najwięcej {settings.max_upload_mb} MB)")
    if not data:
        raise HTTPException(422, "Plik jest pusty")
    content_type, magic = TYPES[ext]
    if not data.startswith(magic):
        raise HTTPException(422, "Zawartość pliku nie zgadza się z jego typem")
    key = f"{user.company_id}/{secrets.token_hex(16)}"
    path = _path(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    tmp.write_bytes(data)
    tmp.replace(path)
    f = StoredFile(company_id=user.company_id, storage_key=key, original_name=name, content_type=content_type,
                   size=len(data), sha256=hashlib.sha256(data).hexdigest(), uploaded_by=user.id)
    db.add(f)
    db.flush()
    return f


def remove(db: Session, f: StoredFile) -> None:
    """Usuwa metadane; plik z dysku znika po zatwierdzeniu transakcji (wywołujący woła discard)."""
    db.delete(f)


def discard(key: str) -> None:
    try:
        _path(key).unlink()
    except FileNotFoundError:
        pass


def download(f: StoredFile) -> Response:
    path = _path(f.storage_key)
    if not path.is_file():
        raise HTTPException(404, "Plik nie istnieje w magazynie (sprawdź kopię zapasową)")
    ascii_name = unicodedata.normalize("NFKD", f.original_name).encode("ascii", "ignore").decode() or "plik"
    ascii_name = ascii_name.replace('"', "").replace(" ", "_")
    disposition = f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(f.original_name)}"
    return Response(path.read_bytes(), media_type=f.content_type,
                    headers={"Content-Disposition": disposition, "X-Content-Type-Options": "nosniff",
                             "Cache-Control": "private, no-store"})


def file_out(f: StoredFile) -> dict:
    return {"file_name": f.original_name, "file_size": f.size, "content_type": f.content_type}
