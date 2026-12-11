"""Dziennik zdarzeń (audit_log) – kto, kiedy, co zmienił."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, Session, mapped_column

from .columns import TS, now
from .db import Base


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    # Zdarzenia konta przed zalogowaniem (np. nieudane logowanie) mogą nie mieć firmy.
    company_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("companies.id"), index=True)
    ts: Mapped[datetime] = mapped_column(TS, default=now, index=True)
    user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(50))
    entity: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    detail: Mapped[dict] = mapped_column(JSONB, default=dict)


def audit(db: Session, user, action: str, entity: str, entity_id: int | None = None, **detail) -> None:
    """Dopisuje zdarzenie do bieżącej transakcji (zatwierdza je commit wywołującego)."""
    db.add(AuditLog(company_id=getattr(user, "company_id", None), user_id=getattr(user, "id", None),
                    action=action, entity=entity, entity_id=entity_id, detail=detail))
