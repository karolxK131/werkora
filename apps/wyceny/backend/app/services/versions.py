"""Wersje projektu, odtwarzanie, duplikowanie i porównywanie."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import EstimateItem, ItemComponent, Project, ProjectSection, ProjectVersion
from .estimate import calculate_data, project_to_dict, summary

ITEM_FIELDS = ["name", "unit", "quantity_formula", "pricing_mode", "difficulty_level", "conditions",
               "inherit_conditions", "source_type", "source_id", "source_code", "source_version", "description",
               "notes", "building", "floor", "room", "stage", "drawing"]
COMP_FIELDS = ["kind", "name", "unit", "price_missing", "supplier_name", "price_is_demo", "material_id",
               "catalog_no", "labor_norm_id", "trade_name", "cost_component"]


def _dec(v):
    return Decimal(v) if v is not None else None


def build_item(d: dict[str, Any]) -> EstimateItem:
    return fill_item(EstimateItem(), d)


def fill_item(it: EstimateItem, d: dict[str, Any]) -> EstimateItem:
    """Ustawia pola pozycji i jej składniki z zapisu (nowa pozycja albo istniejąca przy przywracaniu)."""
    for k in ITEM_FIELDS:
        if k in d:
            setattr(it, k, d.get(k))
    it.quantity = Decimal(d["quantity"])
    it.fixed_unit_price = _dec(d.get("fixed_unit_price"))
    it.components.clear()
    for i, c in enumerate(d.get("components", [])):
        comp = ItemComponent(sort=i, **{k: c.get(k) for k in COMP_FIELDS if k in c})
        comp.qty_per_unit = Decimal(c["qty_per_unit"])
        comp.waste_pct = Decimal(c.get("waste_pct") or "0")
        comp.unit_cost = Decimal(c["unit_cost"])
        comp.norm_hours = Decimal(c.get("norm_hours") or "0")
        comp.hours_by_level = c.get("hours_by_level") or {}
        comp.price_date = datetime.fromisoformat(c["price_date"]) if c.get("price_date") else None
        it.components.append(comp)
    return it


def replace_content(p: Project, data: dict[str, Any]) -> None:
    """Zastępuje sekcje/pozycje projektu zawartością z zapisu (wersji lub innego projektu)."""
    p.sections.clear()
    for si, s in enumerate(data["sections"]):
        sec = ProjectSection(name=s["name"], sort=si, difficulty_level=s.get("difficulty_level"),
                             conditions=s.get("conditions") or [])
        for ii, it in enumerate(s["items"]):
            item = build_item(it)
            item.sort = ii
            sec.items.append(item)
        p.sections.append(sec)


def restore_content(p: Project, data: dict[str, Any]) -> None:
    """Jak ``replace_content``, ale sekcje i pozycje, które nadal istnieją w projekcie, zachowują swoje ID
    (aktualizowane w miejscu). Druga otwarta karta i odnośniki do pozycji działają dalej po przywróceniu,
    a sekcja z Projektowania pamięta swój plan (``source_plan_uid``). Usunięte od tamtej pory sekcje/pozycje
    wracają jako nowe wiersze."""
    old_secs = {s.id: s for s in p.sections}
    old_items = {it.id: it for s in p.sections for it in s.items}
    sections = []
    for si, sd in enumerate(data["sections"]):
        sec = old_secs.pop(sd.get("id"), None) or ProjectSection()
        sec.name, sec.sort, sec.difficulty_level = sd["name"], si, sd.get("difficulty_level")
        sec.conditions = sd.get("conditions") or []
        items = []
        for ii, itd in enumerate(sd["items"]):
            old = old_items.pop(itd.get("id"), None)
            item = fill_item(old, itd) if old is not None else build_item(itd)
            item.sort = ii
            items.append(item)
        sec.items = items
        sections.append(sec)
    p.sections = sections


CALC_SETTINGS = ["method", "surcharges", "level_factors", "condition_factors", "default_level", "conditions",
                 "crew_size", "offer_language", "execution_time", "payment_terms", "warranty_terms", "exclusions",
                 "offer_notes", "scope_description"]


def apply_settings(p: Project, pd: dict[str, Any]) -> None:
    for k in CALC_SETTINGS:
        if k in pd:
            setattr(p, k, pd[k])
    p.vat_rate = Decimal(pd["vat_rate"])
    p.hours_per_day = Decimal(pd.get("hours_per_day") or "8")
    p.productivity = Decimal(pd.get("productivity") or "1")
    p.deadline_days = _dec(pd.get("deadline_days"))
    p.lump_sum_net = _dec(pd.get("lump_sum_net"))


def create_version(db: Session, p: Project, label: str, user_id: int | None) -> ProjectVersion:
    data = project_to_dict(p)
    _, rj = calculate_data(data)
    # Blokada wiersza projektu: dwa równoczesne zapisy nie dostaną tego samego numeru wersji (PostgreSQL;
    # SQLite i tak szereguje zapisy). Blokada trwa do końca transakcji, więc obejmuje też numer oferty.
    db.execute(select(Project.id).where(Project.id == p.id).with_for_update())
    n = (db.scalar(select(func.max(ProjectVersion.number)).where(ProjectVersion.project_id == p.id)) or 0) + 1
    v = ProjectVersion(project_id=p.id, number=n, label=label or f"Wersja {n}", data=data, totals=summary(rj),
                       created_by=user_id)
    db.add(v)
    db.flush()
    return v


def _strip_ids(x):
    if isinstance(x, dict):
        return {k: _strip_ids(v) for k, v in x.items() if k != "id"}
    if isinstance(x, list):
        return [_strip_ids(v) for v in x]
    return x


def is_same_snapshot(last: ProjectVersion, p: Project, label: str, window_s: int = 15) -> bool:
    """Czy ostatnia wersja to ta sama treść i etykieta zapisana przed chwilą (podwójne kliknięcie)."""
    from datetime import timezone

    created = last.created_at if last.created_at.tzinfo else last.created_at.replace(tzinfo=timezone.utc)
    if (datetime.now(timezone.utc) - created).total_seconds() > window_s:
        return False
    if (label or f"Wersja {last.number}") != last.label:
        return False
    return _strip_ids(last.data) == _strip_ids(project_to_dict(p))


def approve(v: ProjectVersion, user_id: int | None) -> None:
    from datetime import datetime, timezone

    v.status, v.approved_by, v.approved_at = "approved", user_id, datetime.now(timezone.utc)


def restore_version(db: Session, p: Project, v: ProjectVersion, user_id: int | None) -> ProjectVersion:
    """Przywraca wersję. Bieżący stan najpierw zapisywany jako nowa wersja (nic nie ginie) – chyba że jest
    identyczny z ostatnią wersją, wtedy kopia byłaby duplikatem. Zwraca kopię albo tę ostatnią wersję."""
    last = db.scalar(select(ProjectVersion).where(ProjectVersion.project_id == p.id)
                     .order_by(ProjectVersion.number.desc()).limit(1))
    if last is not None and _strip_ids(last.data) == _strip_ids(project_to_dict(p)):
        backup = last
    else:
        backup = create_version(db, p, f"Automatyczna kopia przed przywróceniem wersji {v.number}", user_id)
    apply_settings(p, v.data["project"])
    restore_content(p, v.data)
    return backup


def _item_key(section: str, it: dict) -> str:
    return f"{section}|{it.get('source_code') or ''}|{it['name']}"


def _flatten(data: dict, result: dict) -> dict[str, dict]:
    values = {}
    for s in result["sections"]:
        for i in s["items"]:
            values[i["id"]] = i
    out: dict[str, dict] = {}
    for s in data["sections"]:
        for it in s["items"]:
            key = _item_key(s["name"], it)
            r = values.get(str(it["id"]), {})
            entry = out.setdefault(key, {"section": s["name"], "name": it["name"], "unit": it["unit"],
                                         "quantity": Decimal("0"), "value": Decimal("0")})
            entry["quantity"] += Decimal(it["quantity"])
            entry["value"] += Decimal(r.get("value", "0"))
    return out


def compare(a_data: dict, b_data: dict) -> dict[str, Any]:
    _, ra = calculate_data(a_data)
    _, rb = calculate_data(b_data)
    fa, fb = _flatten(a_data, ra), _flatten(b_data, rb)
    rows = []
    for key in list(dict.fromkeys(list(fa) + list(fb))):
        x, y = fa.get(key), fb.get(key)
        status = "added" if x is None else "removed" if y is None else "same"
        base = y or x
        qa = x["quantity"] if x else Decimal("0")
        qb = y["quantity"] if y else Decimal("0")
        va = x["value"] if x else Decimal("0")
        vb = y["value"] if y else Decimal("0")
        if status == "same" and (qa != qb or va != vb):
            status = "changed"
        rows.append({"section": base["section"], "name": base["name"], "unit": base["unit"], "status": status,
                     "qty_a": str(qa), "qty_b": str(qb), "value_a": str(va), "value_b": str(vb),
                     "value_diff": str(vb - va)})
    keys = ["net", "gross", "direct_cost", "cost_total", "margin", "labor_hours"]
    totals = {k: {"a": ra[k], "b": rb[k], "diff": str(Decimal(rb[k]) - Decimal(ra[k]))} for k in keys}
    for c in "MRSTD":
        totals[f"cost_{c}"] = {"a": ra["costs"][c], "b": rb["costs"][c],
                               "diff": str(Decimal(rb["costs"][c]) - Decimal(ra["costs"][c]))}
    return {"items": rows, "totals": totals}
