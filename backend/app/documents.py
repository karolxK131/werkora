"""Kontrola magazynu dokumentów (etap 5a) – narzędzie operatora.

    python -m app.documents check      # każdy dokument: plik istnieje i ma zapisany SHA-256; pliki bez wiersza

Kod wyjścia 0 = wszystko zgodne, 1 = problemy (lista na wyjściu). Sprawdza firmę po firmie (filtr firmy
i RLS działają jak w aplikacji). Plik bez wiersza w bazie („sierota”) powstaje, gdy zapis oferty przerwano
po zapisaniu pliku – nie jest niebezpieczny, ale jest raportowany.
"""

from __future__ import annotations

import argparse
import sys

from sqlalchemy import select


def check(db) -> dict:
    from .models import Document, Tenant
    from .services.documents import DocumentIntegrityError, read
    from .storage import get_storage
    from .tenancy import use_tenant

    report = {"checked": 0, "missing_or_damaged": [], "orphans": []}
    tenant_ids = list(db.scalars(select(Tenant.id)))
    known: set[str] = set()
    for tid in tenant_ids:
        with use_tenant(db, tid):
            for doc in db.scalars(select(Document).order_by(Document.id)):
                known.add(doc.storage_key)
                report["checked"] += 1
                try:
                    read(doc)
                except DocumentIntegrityError as e:
                    report["missing_or_damaged"].append({"tenant": str(tid), "document": doc.id, "error": str(e)})
    st = get_storage()
    for tid in tenant_ids:
        for key in st.keys(f"{tid}/"):
            if key not in known:
                report["orphans"].append(key)
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.documents", description="Magazyn dokumentów")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="sprawdź pliki dokumentów (istnienie, SHA-256, pliki bez wiersza)")
    ap.parse_args(argv)

    from .db import SessionLocal

    with SessionLocal() as db:
        r = check(db)
    print(f"Sprawdzono dokumentów: {r['checked']}")
    for p in r["missing_or_damaged"]:
        print(f"BŁĄD  firma {p['tenant']}: {p['error']}")
    for k in r["orphans"]:
        print(f"UWAGA plik bez wiersza w bazie: {k}")
    ok = not r["missing_or_damaged"]
    print("Wynik: " + ("OK" if ok and not r["orphans"] else "OK (pliki bez wiersza – do przejrzenia)" if ok
                       else "PROBLEMY – odtwórz brakujące pliki z kopii zapasowej"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
