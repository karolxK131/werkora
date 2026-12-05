"""Inicjalizacja bazy: katalog startowy, opcjonalnie dane DEMO i projekt testowy.

Użycie:
    python -m app.seed --admin-email admin@firma.pl --admin-password 'TajneHaslo123' [--demo]
"""

from __future__ import annotations

import argparse
import secrets
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from . import seed_data as S
from .auth import default_tenant, hash_password, password_problem
from .db import SessionLocal
from .models import (
    Assembly,
    AssemblyLabor,
    AssemblyMaterial,
    Client,
    CompanySettings,
    DifficultyFactor,
    LaborNorm,
    LaborTrade,
    Market,
    Material,
    MaterialCategory,
    MaterialPrice,
    Project,
    ProjectSection,
    ProjectTemplate,
    Supplier,
    User,
)
from .routers.settings import SURCHARGE_PRESETS

DEMO_SUPPLIER_PL = "DEMO – ceny fikcyjne (PLN)"
DEMO_SUPPLIER_DE = "DEMO – fiktive Preise (EUR)"


def _category(db: Session, path: str, cache: dict) -> int:
    parent = None
    for i, part in enumerate(path.split("/")):
        key = (parent, part)
        if key not in cache:
            c = db.scalar(select(MaterialCategory).where(MaterialCategory.name == part,
                                                         MaterialCategory.parent_id.is_(parent) if parent is None
                                                         else MaterialCategory.parent_id == parent))
            if c is None:
                c = MaterialCategory(name=part, parent_id=parent, sort=len(cache),
                                     catalog_ref="base:category:" + "/".join(path.split("/")[:i + 1]))
                db.add(c)
                db.flush()
            cache[key] = c.id
        parent = cache[key]
    return parent


def seed_globals(db: Session) -> None:
    """Dane wspólne dla wszystkich firm: rynki."""
    if db.get(Market, "PL"):
        return
    db.add_all([
        Market(code="PL", name="Polska", currency="PLN", default_vat=Decimal("23"), vat_rates=["23", "8", "5", "0"],
               language="pl"),
        Market(code="DE", name="Niemcy", currency="EUR", default_vat=Decimal("19"), vat_rates=["19", "7", "0"],
               language="de"),
    ])
    db.flush()


def seed_start(db: Session) -> None:
    """Biblioteka startowa firmy (D-06 a, Q-2): BEZ cen i bez danych przykładowych.

    Kategorie materiałów, rodzaje prac (stawka 0 – do uzupełnienia), współczynniki trudności i ustawienia
    z zestawem narzutów. catalog_ref wskazuje źródło w katalogu bazowym (przyszła synchronizacja, W-2).
    Wymaga aktywnej firmy w sesji (app/tenancy.py)."""
    if db.scalar(select(CompanySettings)) is not None:
        return
    for i, (code, name, kind, mult) in enumerate(S.FACTORS):
        db.add(DifficultyFactor(code=code, name=name, kind=kind, multiplier=Decimal(mult), sort=i,
                                is_demo=code != "standard"))
    cache: dict = {}
    for path in dict.fromkeys(cat for _c, _n, cat, *_rest in S.MATERIALS):
        _category(db, path, cache)
    for trade in S.TRADES:
        db.add(LaborTrade(name=trade, market="PL", currency="PLN", hourly_rate=Decimal("0")))
        db.add(LaborTrade(name=trade, market="DE", currency="EUR", hourly_rate=Decimal("0")))
    db.add(CompanySettings(name="", default_surcharges=SURCHARGE_PRESETS["wykonawczy"]["surcharges"],
                           payment_terms="Płatność przelewem w terminie 14 dni od daty wystawienia faktury.",
                           warranty_terms="Gwarancja na wykonane prace: 24 miesiące od daty odbioru.",
                           exclusions="Oferta nie obejmuje prac budowlanych (tynkowanie, malowanie), dostawy opraw "
                                      "oświetleniowych dekoracyjnych ani projektu instalacji."))
    db.flush()


def seed_examples(db: Session) -> None:
    """Przykładowa biblioteka – tylko na życzenie (Q-2): materiały bez cen, normy i zestawy DEMO, szablony.

    Normy i zestawy są oznaczone DEMO (do weryfikacji); ceny materiałów nie są dodawane (to robi seed_demo)."""
    if db.scalar(select(LaborNorm).limit(1)) is not None:
        return
    cache: dict = {}
    for code, name, cat, unit, attrs, modules, _pln, _eur in S.MATERIALS:
        db.add(Material(code=code, name=name, category_id=_category(db, cat, cache), unit=unit, attributes=attrs,
                        modules=Decimal(modules) if modules else None, vat_rate=Decimal("23"),
                        catalog_ref=f"base:material:{code}"))
    for code, name, cat, unit, h, hd, hvd, trade in S.LABOR_NORMS:
        db.add(LaborNorm(code=code, name=name, category=cat, unit=unit, norm_hours=Decimal(h),
                         hours_difficult=Decimal(hd) if hd else None,
                         hours_very_difficult=Decimal(hvd) if hvd else None, trade_name=trade, is_demo=True,
                         conditions_note="Czas przykładowy (DEMO) – ustaw własną normę.",
                         catalog_ref=f"base:labor_norm:{code}"))
    db.flush()
    mats = {m.code: m.id for m in db.scalars(select(Material))}
    norms = {n.code: n.id for n in db.scalars(select(LaborNorm))}
    for code, (name, cat, unit, desc, tools, m_list, l_list) in S.ASSEMBLIES.items():
        a = Assembly(code=code, name=name, category=cat, unit=unit, description=desc, tools=tools, is_demo=True,
                     catalog_ref=f"base:assembly:{code}")
        for i, (mc, q, w) in enumerate(m_list):
            a.materials.append(AssemblyMaterial(material_id=mats[mc], quantity=Decimal(q), waste_pct=Decimal(w),
                                                sort=i))
        for i, (nc, q) in enumerate(l_list):
            a.labor.append(AssemblyLabor(labor_norm_id=norms[nc], quantity=Decimal(q), sort=i))
        db.add(a)
    for name, otype, area, desc, sections in S.TEMPLATES:
        db.add(ProjectTemplate(name=name, object_type=otype, area_m2=Decimal(area), description=desc, is_demo=True,
                               data={"sections": [{"name": s, "items": [{"assembly": c, "quantity": str(q)}
                                                                         for c, q in items]}
                                                  for s, items in sections.items()]}))
    db.flush()


def seed_base(db: Session) -> None:
    """Dotychczasowy katalog instalacji lokalnej: rynki + biblioteka startowa + przykłady (w aktywnej firmie)."""
    seed_globals(db)
    seed_start(db)
    seed_examples(db)


def ensure_admin(db: Session, email: str, password: str, name: str = "Administrator",
                 must_change_password: bool = False) -> User:
    u = db.scalar(select(User).where(User.email == email.lower()))
    if u is None:
        u = User(email=email.lower(), name=name, role="admin", password_hash=hash_password(password),
                 must_change_password=must_change_password)
        db.add(u)
        db.flush()
    return u


def seed_demo(db: Session, user: User | None = None) -> Project | None:
    """Dane demonstracyjne: fikcyjny dostawca z cenami, stawki DEMO i projekt testowy Dom 150 m²."""
    if db.scalar(select(Supplier).where(Supplier.name == DEMO_SUPPLIER_PL)):
        return None
    spl = Supplier(name=DEMO_SUPPLIER_PL, country="PL", currency="PLN", is_demo=True,
                   terms="Ceny fikcyjne do demonstracji programu. Nie są to ceny rynkowe.")
    sde = Supplier(name=DEMO_SUPPLIER_DE, country="DE", currency="EUR", is_demo=True,
                   terms="Fiktive Demo-Preise. Keine Marktpreise.")
    db.add_all([spl, sde])
    db.flush()
    mats = {m.code: m for m in db.scalars(select(Material))}
    for code, _n, _c, _u, _a, _m, pln, eur in S.MATERIALS:
        m = mats[code]
        db.add(MaterialPrice(material_id=m.id, supplier_id=spl.id, currency="PLN", purchase_price=Decimal(pln),
                             source="demo", is_demo=True, note="Cena fikcyjna (DEMO)"))
        db.add(MaterialPrice(material_id=m.id, supplier_id=sde.id, currency="EUR", purchase_price=Decimal(eur),
                             source="demo", is_demo=True, note="Fiktiver Preis (DEMO)"))
    for t in db.scalars(select(LaborTrade)):
        pln, eur = S.TRADES[t.name]
        t.hourly_rate = Decimal(pln if t.market == "PL" else eur)
        t.is_demo = True
    db.flush()

    from .routers.projects import factors, next_number  # import lokalny: unika cykli
    from .services.catalog import item_from_assembly
    from .services.estimate import recalc_and_cache

    client = Client(name="Klient demonstracyjny", contact_person="Jan Przykładowy", address="ul. Testowa 1, 00-000 Miasto",
                    email="klient@example.com", notes="Dane fikcyjne (DEMO)")
    db.add(client)
    db.flush()
    lf, cf = factors(db)
    c = db.scalar(select(CompanySettings))
    p = Project(number=next_number(db, c.project_number_prefix or "W"),
                name="DEMO – Dom jednorodzinny 150 m²", client_id=client.id, country="PL", currency="PLN",
                vat_rate=Decimal("8"), object_type="Dom jednorodzinny", installation_type="Instalacja elektryczna kompletna",
                area_m2=Decimal("150"), floors=2, investment_address="ul. Testowa 1, 00-000 Miasto",
                status="in_progress", responsible_id=user.id if user else None,
                surcharges=c.default_surcharges, level_factors=lf, condition_factors=cf, crew_size=2,
                hours_per_day=Decimal("8"), is_demo=True,
                notes="Projekt testowy z pkt 24 zlecenia. Ceny, stawki i normy są danymi DEMO (fikcyjnymi).",
                scope_description="Wykonanie instalacji elektrycznej, teletechnicznej (LAN) i monitoringu CCTV "
                                  "w domu jednorodzinnym o powierzchni 150 m², wraz z rozdzielnicą, trasami "
                                  "kablowymi oraz pomiarami końcowymi.",
                execution_time="4 tygodnie od dnia przekazania frontu robót")
    db.add(p)
    db.flush()
    for si, (sec_name, items) in enumerate(S.DEMO_PROJECT.items()):
        sec = ProjectSection(name=sec_name, sort=si)
        p.sections.append(sec)
        for ii, (code, qty) in enumerate(items):
            a = db.scalar(select(Assembly).where(Assembly.code == code).options(
                selectinload(Assembly.materials).selectinload(AssemblyMaterial.material),
                selectinload(Assembly.labor).selectinload(AssemblyLabor.labor_norm),
                selectinload(Assembly.equipment)))
            it = item_from_assembly(db, a, p, Decimal(qty))
            it.sort = ii
            sec.items.append(it)
    db.flush()
    recalc_and_cache(p)
    return p


def generate_password() -> str:
    alphabet = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789"
    while True:
        pw = "-".join("".join(secrets.choice(alphabet) for _ in range(4)) for _ in range(4))
        if any(c.isdigit() for c in pw) and any(c.isalpha() for c in pw):
            return pw


def main() -> None:
    ap = argparse.ArgumentParser(description="Inicjalizacja bazy (katalog, administrator, opcjonalnie DEMO)")
    ap.add_argument("--admin-email", required=True)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--admin-password", help="hasło administratora (min. 12 znaków)")
    g.add_argument("--generate-password", action="store_true",
                   help="wygeneruj losowe hasło startowe; zmiana wymuszana przy pierwszym logowaniu")
    ap.add_argument("--password-file", help="zapisz wygenerowane hasło do pliku (poza repozytorium)")
    ap.add_argument("--admin-name", default="Administrator")
    ap.add_argument("--demo", action="store_true", help="dodaj dane DEMO i projekt testowy")
    ap.add_argument("--examples", action="store_true",
                    help="wczytaj przykładową bibliotekę (materiały bez cen, normy i zestawy DEMO)")
    ap.add_argument("--company-name", default="Moja firma", help="nazwa pierwszej firmy")
    a = ap.parse_args()
    from .config import settings
    if settings.is_production:
        # D-07 b: produkcja startuje z pustą bazą; żadnych danych demo ani przykładowych kont.
        if a.demo:
            raise SystemExit("Dane DEMO są zablokowane w środowisku produkcyjnym (D-07 b).")
        if a.admin_email.lower().endswith(("@example.com", "@example.org", "@example.net")):
            raise SystemExit("W produkcji podaj prawdziwy adres administratora (nie example.com).")
        if a.admin_password:
            raise SystemExit("W produkcji użyj --generate-password (hasło startowe z wymuszoną zmianą).")
    if a.admin_password and (problem := password_problem(a.admin_password, a.admin_email)):
        raise SystemExit(problem)
    password = a.admin_password or generate_password()
    from .tenants import create_tenant
    from .tenancy import use_tenant
    db = SessionLocal()
    try:
        seed_globals(db)
        existed = db.scalar(select(User).where(User.email == a.admin_email.lower())) is not None
        u = ensure_admin(db, a.admin_email, password, a.admin_name, must_change_password=a.generate_password)
        tid = default_tenant(db, u)
        if tid is None:
            # D-07 b: w produkcji bez przykładów, chyba że świadomie --examples; lokalnie jak dotąd (z przykładami)
            t = create_tenant(db, a.company_name, u, examples=a.examples or (a.demo and not settings.is_production))
            tid = t.id
        with use_tenant(db, tid):
            if a.demo:
                seed_examples(db)
                p = seed_demo(db, u)
                if p:
                    print(f"Projekt testowy: {p.number} – netto {p.total_net} PLN")
            db.commit()
        if existed:
            print(f"Konto {a.admin_email} już istnieje – hasło bez zmian.")
        elif a.generate_password:
            msg = (f"Pierwsze logowanie: {a.admin_email}\nHasło startowe: {password}\n"
                   "Program poprosi o zmianę hasła przy pierwszym logowaniu. Po zmianie to hasło przestaje działać.\n")
            if a.password_file:
                # Hasło tylko w pliku (start.bat pokazuje go w oknie), nigdy w logu.
                Path(a.password_file).write_text(msg, encoding="utf-8")
                print(f"Hasło startowe konta {a.admin_email} zapisano w pliku {a.password_file}.")
            else:
                print(msg)
        print("Gotowe.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
