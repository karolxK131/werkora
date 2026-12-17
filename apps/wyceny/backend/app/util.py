from __future__ import annotations

import ast
import operator
import uuid
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from fastapi import HTTPException

from .limits import QTY_MAX

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


def eval_quantity(formula: str) -> Decimal:
    """Bezpieczne obliczenie wyrażenia przedmiarowego, np. '2*3,5 + 4' (tylko liczby i + - * / nawiasy)."""
    expr = formula.replace(",", ".").strip()
    if not expr:
        raise HTTPException(422, "Puste wyrażenie")
    if len(expr) > 500:
        raise HTTPException(422, "Wyrażenie jest za długie (maks. 500 znaków)")
    try:
        tree = ast.parse(expr, mode="eval")
    except (SyntaxError, RecursionError, MemoryError):
        raise HTTPException(422, f"Niepoprawne wyrażenie: {formula}")

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return Decimal(str(n.value))
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Div) and b == 0:
                raise HTTPException(422, "Dzielenie przez zero w wyrażeniu")
            return _OPS[type(n.op)](a, b)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -ev(n.operand)
        raise HTTPException(422, f"Niedozwolony element wyrażenia: {formula}")

    try:
        val = ev(tree)
        if val < 0:
            raise HTTPException(422, "Ilość nie może być ujemna")
        if val > QTY_MAX:
            raise HTTPException(422, f"Ilość przekracza dopuszczalny zakres ({QTY_MAX})")
        return val.quantize(Decimal("0.0001"))
    except (InvalidOperation, OverflowError, RecursionError):
        raise HTTPException(422, f"Niepoprawne wyrażenie: {formula}")


def jsonable(v: Any) -> Any:
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, bytes):
        return None
    if isinstance(v, uuid.UUID):
        return str(v)
    return v


def row(obj, fields: list[str]) -> dict[str, Any]:
    return {f: jsonable(getattr(obj, f)) for f in fields}


def columns(model) -> list[str]:
    return [c.key for c in model.__table__.columns]


def to_dict(obj, exclude: tuple[str, ...] = ()) -> dict[str, Any]:
    return {c: jsonable(getattr(obj, c)) for c in columns(type(obj)) if c not in exclude}


def check_ref(db, model, id_, msg="Nie znaleziono"):
    """Odwołanie z treści żądania (np. client_id) musi wskazywać obiekt AKTYWNEJ firmy (etap 3b, E3-06).
    db.get przechodzi przez filtr firmy, więc obiekt innej firmy = 404 (zamiast cichego zapisu klucza obcego)."""
    if id_ is not None:
        get_or_404(db, model, id_, msg)


def get_or_404(db, model, id_, msg="Nie znaleziono"):
    obj = db.get(model, id_)
    if obj is None:
        raise HTTPException(404, msg)
    return obj


def escape_like(q: str) -> str:
    """Znaki specjalne LIKE (%, _) w frazie wyszukiwania traktujemy dosłownie (użyć z ``escape="\\"``)."""
    return q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
