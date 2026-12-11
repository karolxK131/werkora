"""Klient API NBP (CURRENCY_DESIGN.md §4.1–4.2). Tylko HTTPS, JSON, biblioteka standardowa.

Bez workera: tabele pobieramy na żądanie – przy wyliczeniu kosztu, przy blokadzie miesiąca albo przyciskiem
„Pobierz kursy” (administrator, szef). Brak tabeli w danym dniu (weekend, święto) = 404 = brak danych.
Zapis idempotentny – istniejący kurs nigdy nie jest nadpisywany.
"""

from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.request
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .models import Currency, ExchangeRate

log = logging.getLogger(__name__)
BASE = "https://api.nbp.pl/api/exchangerates/tables"
MAX_RANGE = 93  # dni na jedno zapytanie (limit NBP)


class NBPError(RuntimeError):
    pass


def _get(url: str) -> list[dict]:
    if os.environ.get("NBP_FETCH", "1") == "0":  # testy, środowisko bez internetu
        raise NBPError("Pobieranie kursów NBP wyłączone (NBP_FETCH=0)")
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "kadry-czas"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:  # noqa: S310 – stały adres https
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return []
        raise NBPError(f"NBP: HTTP {e.code}") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise NBPError(f"NBP niedostępny: {e}") from e


def fetch_tables(table: str, date_from: date, date_to: date) -> list[dict]:
    """Tabele z zakresu (w porcjach po 93 dni)."""
    out: list[dict] = []
    start = date_from
    while start <= date_to:
        end = min(date_to, start + timedelta(days=MAX_RANGE - 1))
        out += _get(f"{BASE}/{table}/{start.isoformat()}/{end.isoformat()}/?format=json")
        start = end + timedelta(days=1)
    return out


def store(db: Session, tables: list[dict]) -> int:
    known = {c.code for c in db.query(Currency.code)}
    rows = []
    for t in tables:
        for r in t.get("rates", []):
            if r.get("code") in known and r.get("mid"):
                rows.append({"source": "NBP", "nbp_table": t["table"], "table_no": t["no"], "currency": r["code"],
                             "rate_type": "mid", "effective_date": date.fromisoformat(t["effectiveDate"]),
                             "rate": Decimal(str(r["mid"]))})
    if not rows:
        return 0
    res = db.execute(insert(ExchangeRate).values(rows).on_conflict_do_nothing(constraint="uq_exchange_rates"))
    return res.rowcount or 0


def backfill(db: Session, date_from: date, date_to: date, tables: tuple[str, ...] = ("A", "B")) -> int:
    n = 0
    for t in tables:
        n += store(db, fetch_tables(t, date_from, date_to))
    return n
