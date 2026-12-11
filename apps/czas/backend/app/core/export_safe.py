"""Neutralizacja formuł w eksportach arkuszy (E1-13, M-06, CSV/formula injection).

Tekst wpisany przez użytkownika (nazwa pozycji, klient, materiał) zaczynający się od
=, +, -, @, tabulatora lub CR mógłby zostać wykonany jako formuła po otwarciu pliku w Excelu.

- XLSX: wartości tekstowe zawsze zapisujemy jako tekst (nigdy jako formułę). Treść się nie zmienia.
- CSV: plik nie ma typów, więc niebezpieczny tekst poprzedzamy apostrofem (zalecenie OWASP).
  Import CSV usuwa ten apostrof, więc eksport -> import zachowuje dane.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

DANGEROUS = ("=", "+", "-", "@", "\t", "\r")


def csv_safe(v: Any) -> Any:
    if isinstance(v, str) and v and v[0] in DANGEROUS:
        return "'" + v
    return v


def csv_safe_row(row: Iterable[Any]) -> list[Any]:
    return [csv_safe(v) for v in row]


def csv_unescape(v: Any) -> Any:
    if isinstance(v, str) and len(v) > 1 and v[0] == "'" and v[1] in DANGEROUS:
        return v[1:]
    return v


def xlsx_append(ws, row: Iterable[Any]) -> None:
    """ws.append z gwarancją, że tekst nie zostanie zapisany jako formuła."""
    ws.append(list(row))
    for cell in ws[ws.max_row]:
        if cell.data_type == "f":
            cell.data_type = "s"
