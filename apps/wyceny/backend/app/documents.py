"""Kontrola magazynu dokumentów (etap 5a) – narzędzie operatora.

    python -m app.documents check      # każdy dokument: plik istnieje i ma zapisany SHA-256; pliki bez wiersza
    python -m app.documents mirror     # kopia plików do magazynu innego dostawcy (MIRROR_S3_*), etap 6a

Kod wyjścia 0 = wszystko zgodne, 1 = problemy (lista na wyjściu). Sprawdza firmę po firmie (filtr firmy
i RLS działają jak w aplikacji). Plik bez wiersza w bazie („sierota”) powstaje, gdy zapis oferty przerwano
po zapisaniu pliku – nie jest niebezpieczny, ale jest raportowany.
"""

from __future__ import annotations

import argparse
import sys

from sqlalchemy import select


def check(db) -> dict:
    from .models import Document, PlanFile, Tenant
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
            known.update(db.scalars(select(PlanFile.storage_key)))  # Werkora: plany Projektowania (faza 5)
    st = get_storage()
    for tid in tenant_ids:
        for key in st.keys(f"{tid}/"):
            if key not in known:
                report["orphans"].append(key)
    return report


def mirror_target():
    """Magazyn kopii plików (inny dostawca niż magazyn główny, np. z blokadą obiektów) – zmienne MIRROR_S3_*."""
    import os

    from .storage import S3Storage

    bucket = (os.environ.get("MIRROR_S3_BUCKET") or "").strip()
    if not bucket:
        raise SystemExit("Brak MIRROR_S3_BUCKET – ustaw magazyn kopii (MIRROR_S3_ENDPOINT_URL, MIRROR_S3_REGION, "
                         "MIRROR_S3_PREFIX, MIRROR_S3_ACCESS_KEY_ID, MIRROR_S3_SECRET_ACCESS_KEY)")
    return S3Storage(bucket, (os.environ.get("MIRROR_S3_ENDPOINT_URL") or "").strip() or None,
                     (os.environ.get("MIRROR_S3_REGION") or "eu-central-1").strip(),
                     (os.environ.get("MIRROR_S3_PREFIX") or "").strip().strip("/"),
                     access_key=os.environ.get("MIRROR_S3_ACCESS_KEY_ID") or None,
                     secret_key=os.environ.get("MIRROR_S3_SECRET_ACCESS_KEY") or None)


def mirror(source, target) -> dict:
    """Kopiuje pliki, których brak w magazynie kopii. Pliki są niezmienne, więc nic nie jest nadpisywane ani
    usuwane; plik o tym samym kluczu i innej treści w kopii = błąd (zgłaszany, nie nadpisywany)."""
    from .storage import StorageError, sha256_bytes

    report = {"source": 0, "copied": 0, "present": 0, "errors": []}
    have = set(target.keys())
    for key in source.keys():
        report["source"] += 1
        if key in have:
            report["present"] += 1
            continue
        try:
            data = source.get(key)
            target.put(key, data)
            if sha256_bytes(target.get(key)) != sha256_bytes(data):
                raise StorageError(f"kopia {key} różni się od oryginału")
            report["copied"] += 1
        except Exception as e:  # noqa: BLE001 – raport zbiera wszystkie problemy, nie przerywa kopii
            report["errors"].append(f"{key}: {e}")
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.documents", description="Magazyn dokumentów")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="sprawdź pliki dokumentów (istnienie, SHA-256, pliki bez wiersza)")
    sub.add_parser("mirror", help="skopiuj brakujące pliki do magazynu kopii (MIRROR_S3_*)")
    a = ap.parse_args(argv)

    if a.cmd == "mirror":
        from .storage import get_storage

        r = mirror(get_storage(), mirror_target())
        print(f"Plików w magazynie: {r['source']}, skopiowano: {r['copied']}, już w kopii: {r['present']}")
        for e in r["errors"]:
            print(f"BŁĄD  {e}")
        return 0 if not r["errors"] else 1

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
