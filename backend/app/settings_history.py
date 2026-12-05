"""Historia zmian ustawień wpływających na wyceny (etap 5b, E5-07).

Każde utworzenie, zmiana i usunięcie stawki robocizny, współczynnika trudności i ustawień firmy zapisuje
w tej samej transakcji wiersz w ``settings_changes``: co, stara → nowa wartość, kto (``session.info["user_id"]``
ustawiane przez ``auth.current_user``), kiedy. Działa niezależnie od trasy, która zmienia dane (także CLI).

Stawki VAT są globalne (tabela ``markets``) i nie da się ich zmienić z aplikacji – zmiana tylko migracją
(E5-06 czeka na księgowego).
"""

from __future__ import annotations

import hashlib
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import event, inspect, insert
from sqlalchemy.orm import Session

SKIP = {"id", "tenant_id", "created_at", "updated_at", "logo_mime", "is_demo"}


def _json(v: Any) -> Any:
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, bytes):
        return "sha256:" + hashlib.sha256(v).hexdigest()  # logo – zapisujemy odcisk, nie plik
    if isinstance(v, dict):
        return {k: _json(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_json(x) for x in v]
    return v


def _tracked():
    from .models import CompanySettings, DifficultyFactor, LaborTrade

    return {LaborTrade: "labor_trade", DifficultyFactor: "difficulty_factor", CompanySettings: "company_settings"}


def _key_label(entity: str, obj) -> tuple[str, str]:
    if entity == "labor_trade":
        return str(obj.id), f"{obj.name} ({obj.market})"
    if entity == "difficulty_factor":
        return obj.code, obj.name or obj.code
    return "firma", "Ustawienia firmy"


def _fields(obj) -> list[str]:
    return [a.key for a in inspect(obj).mapper.column_attrs if a.key not in SKIP]


def _snapshot(obj) -> dict:
    return {f: _json(getattr(obj, f)) for f in _fields(obj)}


@event.listens_for(Session, "after_flush")
def _record(session: Session, _ctx) -> None:
    from .models import SettingsChange

    tracked = _tracked()
    rows: list[dict] = []
    user_id = session.info.get("user_id")
    for objs, action in ((session.new, "create"), (session.dirty, "update"), (session.deleted, "delete")):
        for obj in objs:
            entity = tracked.get(type(obj))
            if entity is None:
                continue
            key, label = _key_label(entity, obj)
            base = {"tenant_id": obj.tenant_id, "entity": entity, "entity_key": key, "label": label[:300],
                    "action": action, "changed_by": user_id, "changed_at": datetime.now(timezone.utc)}
            if action == "create":
                rows.append({**base, "field": None, "old_value": None, "new_value": _snapshot(obj)})
            elif action == "delete":
                rows.append({**base, "field": None, "old_value": _snapshot(obj), "new_value": None})
            else:
                st = inspect(obj)
                for f in _fields(obj):
                    h = st.attrs[f].history
                    if not h.has_changes():
                        continue
                    old = h.deleted[0] if h.deleted else None
                    new = h.added[0] if h.added else None
                    if _json(old) == _json(new):
                        continue  # ta sama wartość zapisana ponownie (np. formularz bez zmian)
                    rows.append({**base, "field": f, "old_value": _json(old), "new_value": _json(new)})
    if rows:
        # Core INSERT na połączeniu sesji: ta sama transakcja, bez ponownego flush w trakcie flush
        session.connection().execute(insert(SettingsChange.__table__), rows)
