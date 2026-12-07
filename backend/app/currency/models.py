from __future__ import annotations

from sqlalchemy import Boolean, SmallInteger, String
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base


class Currency(Base):
    """Waluty ISO 4217 (globalne). Kursy NBP – etap 7 (CURRENCY_DESIGN.md)."""

    __tablename__ = "currencies"
    code: Mapped[str] = mapped_column(String(3), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    minor_units: Mapped[int] = mapped_column(SmallInteger, default=2)
    nbp_table: Mapped[str | None] = mapped_column(String(1))  # 'A' / 'B' / None (tylko kurs ręczny)
    active: Mapped[bool] = mapped_column(Boolean, default=False)
