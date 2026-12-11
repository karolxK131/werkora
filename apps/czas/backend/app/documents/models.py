"""Dokumenty pracownika (po MVP): umowy, badania, szkolenia BHP, uprawnienia – z datą ważności."""

from __future__ import annotations

from datetime import date

from sqlalchemy import BigInteger, CheckConstraint, Date, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.columns import CompanyMixin, TimestampMixin
from ..core.db import Base
from ..files.models import StoredFile

CATEGORIES = {
    "contract": "Umowa",
    "annex": "Aneks / porozumienie",
    "medical": "Badania lekarskie",
    "bhp": "Szkolenie BHP",
    "qualification": "Uprawnienia (np. SEP)",
    "certificate": "Certyfikat / kurs",
    "other": "Inne",
}
CONFIDENTIAL = ("contract", "annex")      # DP2: umowy zawierają wynagrodzenie → tylko szef (D-06) i sam pracownik


class EmployeeDocument(CompanyMixin, TimestampMixin, Base):
    __tablename__ = "employee_documents"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    employee_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    category: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(200))
    issued_on: Mapped[date | None] = mapped_column(Date)
    valid_until: Mapped[date | None] = mapped_column(Date, index=True)
    notes: Mapped[str | None] = mapped_column(Text)
    file_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("stored_files.id", ondelete="SET NULL"))
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))

    file: Mapped[StoredFile | None] = relationship()

    __table_args__ = (
        CheckConstraint("category IN (" + ", ".join(f"'{c}'" for c in CATEGORIES) + ")",
                        name="ck_employee_documents_category"),
        CheckConstraint("valid_until IS NULL OR issued_on IS NULL OR valid_until >= issued_on",
                        name="ck_employee_documents_dates"),
    )
