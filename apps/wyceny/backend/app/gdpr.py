"""Prawa osób z RODO po stronie firmy (etap 7a, E7-04b, decyzja J-3).

Firma (klient SaaS) jest administratorem danych swoich klientów; aplikacja daje jej narzędzia:

* **eksport** wszystkich danych klienta (JSON + wysłane mu oferty PDF) – prawo dostępu i przenoszenia,
* **anonimizacja** na wniosek – dane osobowe znikają z kartoteki, projektów klienta, wersji roboczych i
  dziennika. **Wystawione oferty (PDF) i zatwierdzone wersje zostają** w trybie „przetwarzanie ograniczone”
  do końca okresu przechowywania (``company_settings.offer_retention_years``, domyślnie 6 lat od wystawienia –
  podstawa: ustalenie, dochodzenie i obrona roszczeń, art. 17 ust. 3 lit. e RODO; do potwierdzenia przez
  prawnika). Potem usuwa je zadanie retencji (app/retention.py).

Metoda anonimizacji: zbiór „tokenów” klienta (nazwa, osoba kontaktowa, e-mail, telefon, NIP, adres) jest
zastępowany znacznikiem we wszystkich polach tekstowych i JSON projektów tego klienta, ich wersji roboczych
i wpisów dziennika; adres inwestycji i uwagi projektu są czyszczone w całości. Test przeszukuje wszystkie
tabele firmy, czy żaden token nie został (poza zatrzymanymi dokumentami).
"""
from __future__ import annotations

import io
import json
import re
import zipfile
from datetime import datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .models import AuditLog, Client, CompanySettings, Offer, Project, ProjectVersion
from .util import jsonable, to_dict

MARK = "[dane usunięte]"
CLIENT_FIELDS = ("name", "contact_person", "email", "phone", "address", "tax_id", "notes")
GENERIC_WORDS = {"spółka", "spolka", "akcyjna", "jawna", "komandytowa", "cywilna", "firma", "przedsiębiorstwo",
                 "usługi", "uslugi", "handel", "group", "grupa", "polska"}
PROJECT_CLEAR = ("investment_address", "notes")
PROJECT_TEXT = ("name", "investment_address", "notes", "offer_notes", "scope_description", "execution_time",
                "payment_terms", "warranty_terms", "exclusions", "variant_name")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def tokens(c: Client) -> list[str]:
    """Wartości identyfikujące klienta (dłuższe najpierw – zastępujemy całe frazy, potem krótsze)."""
    vals = {(getattr(c, f) or "").strip() for f in ("name", "contact_person", "email", "phone", "tax_id", "address")}
    for v in list(vals):
        vals.update(line.strip() for line in v.splitlines())  # adres wielowierszowy – także pojedyncze linie
    # pojedyncze człony nazwy i osoby kontaktowej (np. samo nazwisko w opisie) – tylko w danych TEGO klienta
    for f in ("name", "contact_person"):
        for w in re.split(r"[\s,;\-]+", getattr(c, f) or ""):
            if len(w) >= 4 and w.lower().strip(".") not in GENERIC_WORDS:
                vals.add(w)
    return sorted((v for v in vals if len(v) >= 3), key=len, reverse=True)


def scrub_text(text: str, toks: list[str]) -> str:
    if not text:
        return text
    for t in toks:
        text = re.sub(re.escape(t), MARK, text, flags=re.IGNORECASE)
    return text


_NUMBER = re.compile(r"[+-]?\d+([.,]\d+)?([eE][+-]?\d+)?")


def scrub_json(value, toks: list[str]):
    if isinstance(value, str):
        if _NUMBER.fullmatch(value.strip()):
            # liczba zapisana tekstem (ilość, cena w wersji): krótki człon nazwy klienta (np. „1000”) nie może jej
            # zepsuć – wersja przestałaby się otwierać; telefon/NIP (co najmniej 6 cyfr) nadal jest usuwany
            digits = re.sub(r"\D", "", value)
            if any(len(d) >= 6 and d in digits for d in (re.sub(r"\D", "", t) for t in toks)):
                return MARK
            return value
        return scrub_text(value, toks)
    if isinstance(value, list):
        return [scrub_json(v, toks) for v in value]
    if isinstance(value, dict):
        return {k: scrub_json(v, toks) for k, v in value.items()}
    return value


def client_projects(db: Session, cid: int) -> list[Project]:
    return list(db.scalars(select(Project).where(Project.client_id == cid).order_by(Project.id)))


def export_client(db: Session, c: Client) -> bytes:
    """ZIP: dane.json (klient, projekty, oferty) + oferty/*.pdf (dokumenty wysłane klientowi)."""
    from .services.documents import read

    projects = client_projects(db, c.id)
    pids = [p.id for p in projects]
    offers = list(db.scalars(select(Offer).where(Offer.project_id.in_(pids)).order_by(Offer.id))) if pids else []
    data = {
        "format": "wyceny-dane-klienta-1",
        "created_at": _now().isoformat(),
        "client": to_dict(c),
        "projects": [{k: jsonable(getattr(p, k)) for k in ("id", "number", "name", "investment_address", "object_type",
                                                          "status", "deadline", "notes", "created_at")}
                     for p in projects],
        "offers": [{"number": o.number, "project_id": o.project_id, "issued_at": jsonable(o.issued_at),
                    "valid_until": jsonable(o.valid_until), "net": jsonable(o.net), "gross": jsonable(o.gross),
                    "currency": o.currency, "file": f"oferty/{_safe(o.number)}.pdf" if o.document_id else None}
                   for o in offers],
        "note": "Oferty zawierają dane przekazane klientowi. Wewnętrzne kalkulacje kosztów firmy nie są danymi "
                "osobowymi klienta i nie wchodzą do eksportu.",
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("dane.json", json.dumps(data, ensure_ascii=False, indent=1))
        for o in offers:
            if o.document is not None:
                z.writestr(f"oferty/{_safe(o.number)}.pdf", read(o.document))
    return buf.getvalue()


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name)[:80]


def retained_offers(db: Session, cid: int) -> list[Offer]:
    pids = [p.id for p in client_projects(db, cid)]
    return list(db.scalars(select(Offer).where(Offer.project_id.in_(pids)))) if pids else []


def retention_years(db: Session) -> int:
    cs = db.scalar(select(CompanySettings))
    return cs.offer_retention_years if cs else 6


def anonymize_client(db: Session, c: Client) -> dict:
    """Anonimizacja klienta (nieodwracalna). Zwraca podsumowanie (liczby zmienionych rekordów)."""
    from .immutability import allow_anonymize

    if c.anonymized_at is not None:
        return {"already": True}
    allow_anonymize(db)
    toks = tokens(c)
    projects = client_projects(db, c.id)
    pids = [p.id for p in projects]
    for p in projects:
        for f in PROJECT_TEXT:
            v = getattr(p, f)
            if isinstance(v, str):
                setattr(p, f, scrub_text(v, toks))
        for f in PROJECT_CLEAR:
            setattr(p, f, "")
    drafts = list(db.scalars(select(ProjectVersion).where(ProjectVersion.project_id.in_(pids),
                                                          ProjectVersion.status == "draft"))) if pids else []
    for v in drafts:
        data = scrub_json(v.data, toks)
        if isinstance(data.get("client"), dict):
            data["client"] = {k: MARK for k in data["client"]}
        for f in PROJECT_CLEAR:
            if f in data:
                data[f] = ""
        v.data = data
        v.label = scrub_text(v.label, toks)
    conds = [(AuditLog.entity == "client") & (AuditLog.entity_id == c.id)]
    if pids:
        conds.append(AuditLog.project_id.in_(pids))
    logs = list(db.scalars(select(AuditLog).where(or_(*conds))))
    for e in logs:
        e.detail = scrub_json(e.detail or {}, toks)
    for f in CLIENT_FIELDS:
        setattr(c, f, "")
    c.name = f"Klient zanonimizowany #{c.id}"
    c.anonymized_at = _now()
    db.flush()
    kept = retained_offers(db, c.id)
    return {"projects": len(projects), "draft_versions": len(drafts), "log_entries": len(logs),
            "retained_offers": len(kept), "retention_years": retention_years(db)}
