"""Pliki w magazynie (po MVP: dokumenty pracownika, załączniki zadań). Treść na dysku, tu metadane."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from ..core.columns import TS, CompanyMixin, now
from ..core.db import Base


class StoredFile(CompanyMixin, Base):
    __tablename__ = "stored_files"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    storage_key: Mapped[str] = mapped_column(String(80), unique=True)     # losowa nazwa na dysku
    original_name: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(100))
    size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    uploaded_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(TS, default=now)
