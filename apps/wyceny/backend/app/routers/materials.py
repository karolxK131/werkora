"""Baza materiałów, historia cen, import/eksport CSV/XLSX."""

from __future__ import annotations

import csv
import difflib
import io
import re
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from openpyxl import Workbook, load_workbook
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from .. import limits as L
from ..auth import audit, current_user, editor
from ..config import settings as cfg
from .. import markets as M
from ..db import get_db
from ..exports.safe import csv_safe_row, csv_unescape, xlsx_append
from ..models import (
    AssemblyMaterial,
    ItemComponent,
    Manufacturer,
    Material,
    MaterialCategory,
    MaterialPrice,
    Supplier,
    User,
)
from ..services.catalog import current_prices, supplier_comparison
from ..util import check_ref, escape_like, get_or_404, to_dict

router = APIRouter(prefix="/api", tags=["materiały"])


def material_out(m: Material, db: Session, with_prices: bool = False) -> dict:
    d = to_dict(m)
    d["category"] = m.category.name if m.category else None
    d["manufacturer"] = m.manufacturer.name if m.manufacturer else None
    cur = current_prices(db, m.id)
    d["current_prices"] = [
        {"supplier": p.supplier.name, "supplier_id": p.supplier_id, "currency": p.currency,
         "purchase_price": str(p.purchase_price), "sell_price": str(p.sell_price) if p.sell_price else None,
         "valid_from": p.valid_from.isoformat(), "is_demo": p.is_demo}
        for p in sorted(cur, key=lambda x: (x.currency, x.purchase_price))
    ]
    if with_prices:
        d["price_history"] = [
            {**to_dict(p), "supplier": p.supplier.name} for p in m.prices
        ]
        d["comparison"] = supplier_comparison(db, m.id)
    return d


@router.get("/material-categories")
def categories(_: User = Depends(current_user), db: Session = Depends(get_db)):
    cats = db.scalars(select(MaterialCategory).order_by(MaterialCategory.sort, MaterialCategory.name)).all()
    counts = dict(db.execute(select(Material.category_id, func.count()).where(Material.archived.is_(False))
                             .group_by(Material.category_id)).all())
    return [{**to_dict(c), "count": counts.get(c.id, 0)} for c in cats]


class CategoryIn(BaseModel):
    name: str
    parent_id: int | None = None


@router.post("/material-categories")
def create_category(body: CategoryIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    check_ref(db, MaterialCategory, body.parent_id, "Nie znaleziono kategorii nadrzędnej")
    c = MaterialCategory(name=body.name, parent_id=body.parent_id)
    db.add(c)
    db.flush()
    audit(db, user, "create", "material_category", c.id, name=c.name)
    db.commit()
    return to_dict(c)


@router.get("/manufacturers")
def manufacturers(_: User = Depends(current_user), db: Session = Depends(get_db)):
    return [to_dict(m) for m in db.scalars(select(Manufacturer).order_by(Manufacturer.name))]


@router.get("/materials")
def list_materials(q: str = "", category_id: int | None = None, archived: bool = False, limit: int = Query(200, ge=1, le=1000),
                   offset: int = Query(0, ge=0, le=10_000_000), _: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(Material).options(selectinload(Material.category), selectinload(Material.manufacturer))
    stmt = stmt.where(Material.archived.is_(archived))
    if q:
        like = f"%{escape_like(q)}%"  # „%” i „_” w wyszukiwarce są zwykłymi znakami
        stmt = stmt.where(or_(Material.name.ilike(like, escape="\\"), Material.code.ilike(like, escape="\\"),
                              Material.catalog_no.ilike(like, escape="\\"), Material.ean.ilike(like, escape="\\")))
    if category_id:
        sub = [category_id] + list(db.scalars(select(MaterialCategory.id)
                                              .where(MaterialCategory.parent_id == category_id)))
        stmt = stmt.where(Material.category_id.in_(sub))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Material.name).limit(min(limit, 1000)).offset(offset)).all()
    return {"total": total, "items": [material_out(m, db) for m in rows]}


class MaterialIn(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1)
    category_id: int | None = None
    unit: str = "szt"
    manufacturer: str = ""
    catalog_no: str = ""
    ean: str = Field(default="", max_length=20)
    image_url: str = ""
    vat_rate: Decimal = Field(default=Decimal("23"), ge=0, le=100)
    attributes: dict = {}
    modules: Decimal | None = Field(default=None, gt=0, le=1000)
    description: str = ""


def _manufacturer(db: Session, name: str) -> int | None:
    name = (name or "").strip()
    if not name:
        return None
    m = db.scalar(select(Manufacturer).where(Manufacturer.name == name))
    if m is None:
        m = Manufacturer(name=name)
        db.add(m)
        db.flush()
    return m.id


@router.get("/materials/{mid}")
def get_material(mid: int, _: User = Depends(current_user), db: Session = Depends(get_db)):
    return material_out(get_or_404(db, Material, mid), db, with_prices=True)


@router.post("/materials")
def create_material(body: MaterialIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    if db.scalar(select(Material).where(Material.code == body.code)):
        raise HTTPException(409, f"Materiał o kodzie {body.code} już istnieje")
    check_ref(db, MaterialCategory, body.category_id, "Nie znaleziono kategorii")
    data = body.model_dump()
    data["manufacturer_id"] = _manufacturer(db, data.pop("manufacturer"))
    m = Material(**data)
    db.add(m)
    db.flush()
    audit(db, user, "create", "material", m.id, code=m.code)
    db.commit()
    return material_out(m, db, True)


@router.put("/materials/{mid}")
def update_material(mid: int, body: MaterialIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    m = get_or_404(db, Material, mid)
    other = db.scalar(select(Material).where(Material.code == body.code, Material.id != mid))
    if other:
        raise HTTPException(409, f"Kod {body.code} jest już używany")
    check_ref(db, MaterialCategory, body.category_id, "Nie znaleziono kategorii")
    data = body.model_dump()
    data["manufacturer_id"] = _manufacturer(db, data.pop("manufacturer"))
    for k, v in data.items():
        setattr(m, k, v)
    m.is_demo = False
    audit(db, user, "update", "material", m.id)
    db.commit()
    return material_out(m, db, True)


@router.post("/materials/{mid}/archive")
def archive_material(mid: int, archived: bool = True, user: User = Depends(editor), db: Session = Depends(get_db)):
    m = get_or_404(db, Material, mid)
    m.archived = archived
    audit(db, user, "archive" if archived else "unarchive", "material", m.id)
    db.commit()
    return {"ok": True}


@router.delete("/materials/{mid}")
def delete_material(mid: int, user: User = Depends(editor), db: Session = Depends(get_db)):
    m = get_or_404(db, Material, mid)
    used = db.scalar(select(func.count()).select_from(AssemblyMaterial).where(AssemblyMaterial.material_id == mid))
    used_p = db.scalar(select(func.count()).select_from(ItemComponent).where(ItemComponent.material_id == mid))
    if used or used_p:
        raise HTTPException(409, f"Materiał jest używany ({used} zestawów, {used_p} pozycji w projektach). "
                                 f"Zarchiwizuj go zamiast usuwać.")
    db.delete(m)
    audit(db, user, "delete", "material", mid, code=m.code, name=m.name)
    db.commit()
    return {"ok": True}


class PriceIn(BaseModel):
    supplier_id: int
    currency: str = Field(pattern="^[A-Z]{3}$")
    list_price: Decimal | None = Field(default=None, ge=0, le=L.PRICE_MAX)
    purchase_price: Decimal | None = Field(default=None, ge=0, le=L.PRICE_MAX)
    sell_price: Decimal | None = Field(default=None, ge=0, le=L.PRICE_MAX)
    note: str = ""


def add_price(db: Session, m: Material, s: Supplier, currency: str, list_price, purchase_price, sell_price,
              source: str, note: str = "") -> MaterialPrice | None:
    if purchase_price is None:
        if list_price is None:
            raise HTTPException(422, "Podaj cenę zakupu albo cenę katalogową")
        purchase_price = (Decimal(list_price) * (1 - s.discount_pct / 100)).quantize(Decimal("0.0001"))
    for v in (list_price, purchase_price, sell_price):  # NaN/Infinity psują sumy w projektach i panelu
        if v is not None and (not Decimal(v).is_finite() or Decimal(v) < 0 or Decimal(v) > L.PRICE_MAX):
            raise HTTPException(422, f"Niepoprawna cena: {v}")
    last = next((p for p in current_prices(db, m.id, currency) if p.supplier_id == s.id), None)
    if sell_price is None and last is not None:
        sell_price = last.sell_price  # nowa cena zakupu nie kasuje ustawionej wcześniej ceny sprzedaży
    if last and last.purchase_price == Decimal(purchase_price) and last.sell_price == sell_price \
            and last.list_price == list_price:
        return None  # bez zmian – nie dublujemy historii
    p = MaterialPrice(material_id=m.id, supplier_id=s.id, currency=currency, list_price=list_price,
                      purchase_price=purchase_price, sell_price=sell_price, source=source, note=note)
    db.add(p)
    db.flush()
    return p


@router.post("/materials/{mid}/prices")
def create_price(mid: int, body: PriceIn, user: User = Depends(editor), db: Session = Depends(get_db)):
    m = get_or_404(db, Material, mid)
    s = get_or_404(db, Supplier, body.supplier_id, "Nie znaleziono dostawcy")
    M.require_currency(body.currency)
    p = add_price(db, m, s, body.currency, body.list_price, body.purchase_price, body.sell_price, "manual",
                  body.note)
    if p:
        audit(db, user, "add_price", "material", m.id, supplier=s.name, currency=body.currency,
              purchase_price=str(p.purchase_price))
    db.commit()
    db.refresh(m)
    out = material_out(m, db, True)
    if p is not None and p.purchase_price == 0:
        out["warnings"] = ["Cena zakupu wynosi 0 – koszt pozycji z tym materiałem będzie zerowy, a ostrzeżenie "
                           "o braku ceny zniknie. Upewnij się, że to zamierzone."]
    return out


# ---------- import / eksport ----------

COLUMNS = ["kod", "nazwa", "kategoria", "jednostka", "producent", "nr_katalogowy", "ean", "vat", "moduly",
           "typ", "zyly", "przekroj", "material_zyly", "opis", "dostawca", "waluta", "cena_katalogowa",
           "cena_zakupu", "cena_sprzedazy"]


def _dec(v) -> Decimal | None:
    if v is None or str(v).strip() == "":
        return None
    try:
        d = Decimal(str(v).replace(" ", "").replace(",", "."))
    except InvalidOperation:
        raise ValueError(f"niepoprawna liczba '{v}'")
    if not d.is_finite():  # „NaN”, „Infinity” – Decimal je przyjmuje, ale potem psują ceny i sumy
        raise ValueError(f"niepoprawna liczba '{v}'")
    return d


class ImportTooLarge(Exception):
    pass


XLSX_MAX_UNPACKED = 200 * 1024 * 1024  # ochrona przed „bombą ZIP” (E7-02)


def _check_xlsx_archive(content: bytes) -> None:
    """XLSX to archiwum ZIP: sprawdzamy rozmiar po rozpakowaniu i stopień kompresji, zanim otworzy je openpyxl."""
    import zipfile

    try:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            infos = z.infolist()
    except zipfile.BadZipFile as e:
        raise ValueError("plik nie jest poprawnym XLSX") from e
    total = sum(i.file_size for i in infos)
    if len(infos) > 1000 or total > XLSX_MAX_UNPACKED or (content and total / len(content) > 200):
        raise ImportTooLarge("Plik XLSX po rozpakowaniu jest za duży.")


def _decode_csv(content: bytes) -> tuple[str, str | None]:
    """UTF-8 (z BOM lub bez); gdy to nie UTF-8 – Windows-1250 (Excel w Polsce) z ostrzeżeniem. Nigdy po cichu
    nie zamieniamy nieczytelnych bajtów na „�”."""
    try:
        return content.decode("utf-8-sig"), None
    except UnicodeDecodeError:
        pass
    try:
        return content.decode("cp1250"), ("Plik nie jest w UTF-8 – odczytano go jako Windows-1250 (polskie znaki). "
                                          "Sprawdź podgląd; najlepiej zapisz plik jako CSV UTF-8.")
    except UnicodeDecodeError as e:
        raise ValueError("nieznane kodowanie pliku – zapisz go jako CSV UTF-8") from e


def _rows_from_upload(name: str, content: bytes, max_rows: int | None = None, warnings: list[str] | None = None) -> list[dict]:
    max_rows = max_rows or cfg.import_max_rows
    rows: list[dict] = []

    def add(row: dict) -> None:
        if len(rows) >= max_rows:
            raise ImportTooLarge(f"Plik ma więcej niż {max_rows} wierszy – podziel go na części.")
        rows.append(row)

    if name.lower().endswith((".xlsx", ".xlsm")):
        _check_xlsx_archive(content)
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        ws = wb.active
        it = ws.iter_rows(values_only=True)
        first = next(it, None)
        if first is None:
            raise ValueError("plik jest pusty (brak wiersza nagłówka)")
        header = [str(h or "").strip().lower() for h in first]
        for r in it:
            if any(c is not None and str(c).strip() for c in r):
                add(dict(zip(header, r)))
        return rows
    text, warn = _decode_csv(content)
    if warn and warnings is not None:
        warnings.append(warn)
    lines = text.splitlines()
    if not lines or not lines[0].strip():
        raise ValueError("plik jest pusty (brak wiersza nagłówka)")
    try:
        dialect = csv.Sniffer().sniff(lines[0], delimiters=";,\t")
    except csv.Error as e:
        raise ValueError("nie rozpoznano separatora kolumn – użyj średnika, przecinka lub tabulatora") from e
    rdr = csv.DictReader(io.StringIO(text), dialect=dialect)
    for r in rdr:
        add({(k or "").strip().lower(): csv_unescape(v) for k, v in r.items()})
    return rows


def _category(db: Session, path: str) -> int | None:
    if not path:
        return None
    parent = None
    for part in [p.strip() for p in str(path).split("/") if p.strip()]:
        c = db.scalar(select(MaterialCategory).where(MaterialCategory.name == part,
                                                     MaterialCategory.parent_id == parent if parent
                                                     else MaterialCategory.parent_id.is_(None)))
        if c is None:
            c = MaterialCategory(name=part, parent_id=parent)
            db.add(c)
            db.flush()
        parent = c.id
    return parent


@router.post("/materials/import")
async def import_materials(file: UploadFile = File(...), dry_run: bool = False, confirm_new_suppliers: bool = False,
                           user: User = Depends(editor), db: Session = Depends(get_db)):
    """Import materiałów i cennika z CSV/XLSX. Kolumny: patrz /api/materials/import-template.

    Nieznani dostawcy (np. literówka w nazwie) NIE są zakładani po cichu: podgląd (dry_run) i wynik zawierają
    ``new_suppliers`` (z podobnymi istniejącymi nazwami), a zapis wymaga ``confirm_new_suppliers=true``."""
    limit = cfg.import_max_mb * 1024 * 1024
    content = await file.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(413, f"Plik jest za duży (limit {cfg.import_max_mb} MB).")
    warnings: list[str] = []
    try:
        rows = _rows_from_upload(file.filename or "", content, warnings=warnings)
    except ImportTooLarge as e:
        raise HTTPException(413, str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(422, f"Nie udało się odczytać pliku: {e}")
    created = updated = prices = 0
    errors: list[str] = []
    new_suppliers: dict[str, dict] = {}
    known = {x.name: x for x in db.scalars(select(Supplier))}
    for n, r in enumerate(rows, start=2):
        try:
            code = str(r.get("kod") or "").strip()
            name = str(r.get("nazwa") or "").strip()
            if not code or not name:
                raise ValueError("wymagane kolumny 'kod' i 'nazwa'")
            m = db.scalar(select(Material).where(Material.code == code))
            attrs = {k: str(r[k]).strip() for k in ("typ", "zyly", "przekroj", "material_zyly")
                     if r.get(k) not in (None, "")}
            if m is None:
                m = Material(code=code, name=name)
                db.add(m)
                created += 1
            else:
                updated += 1
            m.name = name
            if r.get("jednostka"):
                m.unit = str(r["jednostka"]).strip()
            if r.get("kategoria"):
                m.category_id = _category(db, str(r["kategoria"]))
            if r.get("producent"):
                m.manufacturer_id = _manufacturer(db, str(r["producent"]))
            for col, attr in (("nr_katalogowy", "catalog_no"), ("ean", "ean"), ("opis", "description")):
                if r.get(col) not in (None, ""):
                    setattr(m, attr, str(r[col]).strip())
            vat, mods = _dec(r.get("vat")), _dec(r.get("moduly"))
            if vat is not None:
                if not 0 <= vat <= 100:
                    raise ValueError(f"VAT musi być w zakresie 0–100% (jest {vat})")
                m.vat_rate = vat
            if mods is not None:
                if not 0 < mods <= 1000:
                    raise ValueError(f"liczba modułów musi być większa od 0 i nie większa niż 1000 (jest {mods})")
                m.modules = mods
            if attrs:
                m.attributes = {**(m.attributes or {}), **attrs}
            db.flush()
            lp, pp, sp = _dec(r.get("cena_katalogowa")), _dec(r.get("cena_zakupu")), _dec(r.get("cena_sprzedazy"))
            if lp is not None or pp is not None:
                sname = str(r.get("dostawca") or "").strip()
                cur = str(r.get("waluta") or "").strip().upper()
                if not sname or not cur:
                    raise ValueError("cena wymaga kolumn 'dostawca' i 'waluta'")
                if not re.fullmatch(r"[A-Z]{3}", cur):
                    raise ValueError(f"niepoprawna waluta '{cur}' (kod 3-literowy, np. PLN)")
                try:
                    M.require_currency(cur)
                except HTTPException as e:
                    raise ValueError(str(e.detail)) from e
                for label, v in (("cena katalogowa", lp), ("cena zakupu", pp), ("cena sprzedaży", sp)):
                    if v is not None and not 0 <= v <= L.PRICE_MAX:
                        raise ValueError(f"{label} poza zakresem (0–{L.PRICE_MAX})")
                s = known.get(sname)
                if s is None:
                    # nieznany dostawca – tylko po potwierdzeniu (literówka nie może po cichu założyć nowego)
                    similar = difflib.get_close_matches(sname, list(known), n=3, cutoff=0.6)
                    new_suppliers.setdefault(sname, {"name": sname, "currency": cur, "similar": similar, "rows": 0})
                    new_suppliers[sname]["rows"] += 1
                    if not confirm_new_suppliers:
                        continue  # bez potwierdzenia nie zapisujemy ceny od nowego dostawcy
                    s = Supplier(name=sname, currency=cur)
                    db.add(s)
                    db.flush()
                    known[sname] = s
                if add_price(db, m, s, cur, lp, pp, sp, "import", file.filename or ""):
                    prices += 1
        except (ValueError, HTTPException) as e:
            msg = e.detail if isinstance(e, HTTPException) else str(e)
            errors.append(f"Wiersz {n}: {msg}")
    new_list = list(new_suppliers.values())
    needs_confirm = bool(new_list) and not confirm_new_suppliers
    if new_list:
        warnings.append("W pliku są dostawcy, których nie ma w bazie: " + ", ".join(x["name"] for x in new_list) +
                        ". Sprawdź, czy to nie literówki – nowych dostawców zakładamy dopiero po potwierdzeniu.")
    if dry_run or errors or needs_confirm:
        db.rollback()
        return {"created": created, "updated": updated, "prices": prices, "errors": errors,
                "applied": False, "new_suppliers": new_list, "needs_confirmation": needs_confirm and not errors,
                "warnings": warnings}
    audit(db, user, "import", "material", None, file=file.filename, created=created, updated=updated,
          prices=prices, new_suppliers=[x["name"] for x in new_list])
    db.commit()
    return {"created": created, "updated": updated, "prices": prices, "errors": [], "applied": True,
            "new_suppliers": new_list, "needs_confirmation": False, "warnings": warnings}


def _category_path(cid: int | None, cats: dict[int, MaterialCategory]) -> str:
    """„Nadrzędna/Podrzędna” – tak samo jak oczekuje import (inaczej ponowny import tworzy nowe kategorie główne)."""
    parts: list[str] = []
    while cid is not None and cid in cats and len(parts) < 10:
        parts.append(cats[cid].name)
        cid = cats[cid].parent_id
    return "/".join(reversed(parts))


def _export_rows(db: Session) -> list[list]:
    out = []
    cats = {c.id: c for c in db.scalars(select(MaterialCategory))}
    mats = db.scalars(select(Material).where(Material.archived.is_(False)).order_by(Material.code)).all()
    for m in mats:
        base = [m.code, m.name, _category_path(m.category_id, cats), m.unit,
                m.manufacturer.name if m.manufacturer else "", m.catalog_no, m.ean, str(m.vat_rate),
                str(m.modules) if m.modules is not None else "", m.attributes.get("typ", ""),
                m.attributes.get("zyly", ""), m.attributes.get("przekroj", ""),
                m.attributes.get("material_zyly", ""), m.description]
        cur = current_prices(db, m.id)
        if not cur:
            out.append(base + ["", "", "", "", ""])
        for p in cur:
            out.append(base + [p.supplier.name, p.currency, str(p.list_price or ""), str(p.purchase_price),
                               str(p.sell_price or "")])
    return out


@router.get("/materials/export/{fmt}")
def export_materials(fmt: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = _export_rows(db)
    if fmt in ("csv", "xlsx"):
        audit(db, user, "export_materials", "material", None, format=fmt, rows=len(rows))  # E7-04a
        db.commit()
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=";")
        w.writerow(COLUMNS)
        w.writerows(csv_safe_row(r) for r in rows)
        data = ("﻿" + buf.getvalue()).encode("utf-8")
        return StreamingResponse(io.BytesIO(data), media_type="text/csv",
                                 headers={"Content-Disposition": "attachment; filename=materialy.csv"})
    if fmt == "xlsx":
        wb = Workbook()
        ws = wb.active
        ws.title = "Materiały"
        xlsx_append(ws, COLUMNS)
        for r in rows:
            xlsx_append(ws, r)
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                 headers={"Content-Disposition": "attachment; filename=materialy.xlsx"})
    raise HTTPException(404, "Format: csv lub xlsx")


@router.get("/materials-import-template")
def import_template(_: User = Depends(current_user)):
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(COLUMNS)
    w.writerow(["PRZ-001", "Przewód YDYp 3x2,5", "Przewody i kable/YDYp", "m", "", "", "", "23", "", "YDYp",
                "3", "2.5", "Cu", "", "Moja hurtownia", "PLN", "", "", ""])
    data = ("﻿" + buf.getvalue()).encode("utf-8")
    return StreamingResponse(io.BytesIO(data), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=szablon_importu.csv"})
