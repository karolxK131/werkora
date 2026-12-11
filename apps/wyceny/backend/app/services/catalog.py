"""Pobieranie danych z bibliotek do projektu (snapshot) i wybór cen."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    Assembly,
    EstimateItem,
    ItemComponent,
    LaborNorm,
    LaborTrade,
    Material,
    MaterialPrice,
    Project,
)


@dataclass
class PriceChoice:
    unit_cost: Decimal
    supplier_name: str
    price_date: datetime | None
    is_demo: bool
    missing: bool
    price_id: int | None = None


def current_prices(db: Session, material_id: int, currency: str | None = None) -> list[MaterialPrice]:
    """Najnowsza cena dla każdej pary (dostawca, waluta)."""
    stmt = select(MaterialPrice).where(MaterialPrice.material_id == material_id)
    if currency:
        stmt = stmt.where(MaterialPrice.currency == currency)
    rows = db.scalars(stmt.order_by(MaterialPrice.valid_from.desc(), MaterialPrice.id.desc())).all()
    latest: dict[tuple[int, str], MaterialPrice] = {}
    for r in rows:
        latest.setdefault((r.supplier_id, r.currency), r)
    return list(latest.values())


def choose_price(db: Session, material: Material, project: Project) -> PriceChoice:
    """Wybór ceny: tylko w walucie projektu (brak automatycznego przenoszenia między rynkami).

    1. preferowany dostawca projektu, jeśli ma cenę;
    2. w przeciwnym razie najniższa aktualna cena zakupu wśród aktywnych dostawców.
    """
    prices = [p for p in current_prices(db, material.id, project.currency) if p.supplier.active]
    if not prices:
        return PriceChoice(Decimal("0"), "", None, False, True)
    chosen = None
    if project.preferred_supplier_id:
        chosen = next((p for p in prices if p.supplier_id == project.preferred_supplier_id), None)
    if chosen is None:
        chosen = min(prices, key=lambda p: (p.purchase_price, p.id))
    return PriceChoice(chosen.purchase_price, chosen.supplier.name, chosen.valid_from, chosen.is_demo, False,
                       chosen.id)


def labor_rate(db: Session, trade_name: str, project: Project) -> tuple[Decimal, bool]:
    """Stawka dla rodzaju pracy na rynku projektu. Zwraca (stawka, czy_dane_demo)."""
    t = db.scalar(
        select(LaborTrade).where(LaborTrade.name == trade_name, LaborTrade.market == project.country,
                                 LaborTrade.currency == project.currency)
    )
    if t is None:
        return Decimal("0"), False
    return t.hourly_rate, t.is_demo


def _levels(n: LaborNorm) -> dict[str, str]:
    d = {}
    if n.hours_difficult is not None:
        d["difficult"] = str(n.hours_difficult)
    if n.hours_very_difficult is not None:
        d["very_difficult"] = str(n.hours_very_difficult)
    return d


def material_component(db: Session, m: Material, project: Project, qty: Decimal, waste: Decimal,
                       sort: int) -> ItemComponent:
    pc = choose_price(db, m, project)
    return ItemComponent(
        sort=sort,
        kind="material",
        name=m.name,
        unit=m.unit,
        qty_per_unit=qty,
        waste_pct=waste,
        unit_cost=pc.unit_cost,
        price_missing=pc.missing,
        price_date=pc.price_date,
        supplier_name=pc.supplier_name,
        price_is_demo=pc.is_demo,
        material_id=m.id,
        catalog_no=m.catalog_no,
    )


def labor_component(db: Session, n: LaborNorm, project: Project, qty: Decimal, sort: int) -> ItemComponent:
    rate, is_demo = labor_rate(db, n.trade_name, project)
    return ItemComponent(
        sort=sort,
        kind="labor",
        name=n.name,
        unit=n.unit,
        qty_per_unit=qty,
        unit_cost=rate,
        price_missing=rate == 0,
        price_is_demo=is_demo,
        labor_norm_id=n.id,
        norm_hours=n.norm_hours,
        hours_by_level=_levels(n),
        trade_name=n.trade_name,
    )


def item_from_assembly(db: Session, a: Assembly, project: Project, quantity: Decimal) -> EstimateItem:
    item = EstimateItem(
        name=a.name,
        unit=a.unit,
        quantity=quantity,
        source_type="assembly",
        source_id=a.id,
        source_code=a.code,
        source_version=a.version,
        description=a.description,
    )
    sort = 0
    for am in a.materials:
        item.components.append(material_component(db, am.material, project, am.quantity, am.waste_pct, sort))
        sort += 1
    for al in a.labor:
        item.components.append(labor_component(db, al.labor_norm, project, al.quantity, sort))
        sort += 1
    for ae in a.equipment:
        if ae.currency != project.currency:
            cost, missing = Decimal("0"), True
        else:
            cost, missing = ae.unit_cost, False
        item.components.append(
            ItemComponent(sort=sort, kind="equipment", name=ae.name, unit=ae.unit, qty_per_unit=ae.quantity,
                          unit_cost=cost, price_missing=missing)
        )
        sort += 1
    return item


def item_from_material(db: Session, m: Material, project: Project, quantity: Decimal) -> EstimateItem:
    item = EstimateItem(name=m.name, unit=m.unit, quantity=quantity, source_type="material", source_id=m.id,
                        source_code=m.code)
    item.components.append(material_component(db, m, project, Decimal("1"), Decimal("0"), 0))
    return item


def item_from_labor(db: Session, n: LaborNorm, project: Project, quantity: Decimal) -> EstimateItem:
    item = EstimateItem(name=n.name, unit=n.unit, quantity=quantity, source_type="labor", source_id=n.id,
                        source_code=n.code)
    item.components.append(labor_component(db, n, project, Decimal("1"), 0))
    return item


def refresh_prices(db: Session, project: Project, item_ids: set[int] | None = None) -> list[dict]:
    """Świadoma aktualizacja cen materiałów i stawek w projekcie (na żądanie użytkownika).

    Zwraca listę zmian (stara -> nowa cena), aby użytkownik widział, co się zmieniło.
    """
    changes = []
    for s in project.sections:
        for it in s.items:
            if item_ids is not None and it.id not in item_ids:
                continue
            for c in it.components:
                if c.kind == "material" and c.material_id:
                    m = db.get(Material, c.material_id)
                    if m is None:
                        continue
                    pc = choose_price(db, m, project)
                    if pc.missing:
                        continue
                    if pc.unit_cost != c.unit_cost:
                        changes.append({"item": it.name, "component": c.name, "old": str(c.unit_cost),
                                        "new": str(pc.unit_cost), "supplier": pc.supplier_name})
                    c.unit_cost, c.supplier_name, c.price_date = pc.unit_cost, pc.supplier_name, pc.price_date
                    c.price_is_demo, c.price_missing = pc.is_demo, False
                elif c.kind == "labor" and c.trade_name:
                    rate, is_demo = labor_rate(db, c.trade_name, project)
                    if rate and rate != c.unit_cost:
                        changes.append({"item": it.name, "component": c.name, "old": str(c.unit_cost),
                                        "new": str(rate), "supplier": c.trade_name})
                        c.unit_cost, c.price_is_demo, c.price_missing = rate, is_demo, False
    return changes


def supplier_comparison(db: Session, material_id: int) -> list[dict]:
    rows = current_prices(db, material_id)
    out = []
    for r in sorted(rows, key=lambda x: (x.currency, x.purchase_price)):
        out.append({
            "supplier_id": r.supplier_id,
            "supplier": r.supplier.name,
            "currency": r.currency,
            "purchase_price": str(r.purchase_price),
            "list_price": str(r.list_price) if r.list_price is not None else None,
            "sell_price": str(r.sell_price) if r.sell_price is not None else None,
            "valid_from": r.valid_from.isoformat(),
            "is_demo": r.is_demo,
        })
    # oznacz najkorzystniejszą cenę w każdej walucie
    best: dict[str, Decimal] = {}
    for o in out:
        v = Decimal(o["purchase_price"])
        best[o["currency"]] = min(best.get(o["currency"], v), v)
    for o in out:
        o["best"] = Decimal(o["purchase_price"]) == best[o["currency"]]
    return out
