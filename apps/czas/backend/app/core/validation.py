"""Komunikaty błędów walidacji po polsku (zamiast surowych komunikatów pydantic po angielsku)."""

from __future__ import annotations

from pydantic import ValidationError

PL = {
    "missing": "to pole jest wymagane",
    "string_too_short": "wartość jest za krótka (min. {min_length} zn.)",
    "string_too_long": "wartość jest za długa (maks. {max_length} zn.)",
    "string_pattern_mismatch": "niedozwolona wartość",
    "greater_than": "wartość musi być większa niż {gt}",
    "greater_than_equal": "wartość nie może być mniejsza niż {ge}",
    "less_than": "wartość musi być mniejsza niż {lt}",
    "less_than_equal": "wartość nie może być większa niż {le}",
    "int_parsing": "podaj liczbę całkowitą",
    "int_type": "podaj liczbę całkowitą",
    "float_parsing": "podaj liczbę",
    "decimal_parsing": "podaj liczbę",
    "decimal_type": "podaj liczbę",
    "decimal_max_places": "za dużo miejsc po przecinku (maks. {decimal_places})",
    "decimal_whole_digits": "liczba jest za duża",
    "decimal_max_digits": "liczba jest za duża",
    "date_parsing": "nieprawidłowa data",
    "date_from_datetime_parsing": "nieprawidłowa data",
    "date_type": "nieprawidłowa data",
    "time_parsing": "nieprawidłowa godzina",
    "time_type": "nieprawidłowa godzina",
    "datetime_parsing": "nieprawidłowa data i godzina",
    "bool_parsing": "podaj wartość tak/nie",
    "bool_type": "podaj wartość tak/nie",
    "string_type": "podaj tekst",
    "list_type": "podaj listę",
    "too_long": "za dużo pozycji (maks. {max_length})",
    "too_short": "za mało pozycji (min. {min_length})",
    "json_invalid": "nieprawidłowe dane (JSON)",
    "literal_error": "niedozwolona wartość",
    "enum": "niedozwolona wartość",
    "value_error.email": "nieprawidłowy adres e-mail",
}
FIELD = {
    "first_name": "Imię", "last_name": "Nazwisko", "email": "E-mail", "name": "Nazwa", "title": "Tytuł",
    "amount": "Kwota", "valid_from": "Data od", "valid_to": "Data do", "start_date": "Początek",
    "end_date": "Koniec", "reason": "Powód", "budget_hours": "Budżet godzin", "break_minutes": "Przerwa",
    "comment": "Komentarz", "minutes": "Czas", "notes": "Uwagi", "password": "Hasło",
}


def message(err: dict) -> str:
    """Jeden błąd pydantic → krótki komunikat po polsku („Pole: opis”)."""
    typ = err.get("type", "")
    ctx = err.get("ctx") or {}
    if typ == "value_error":
        # własne walidatory (ValueError("…po polsku…")) – zostawiamy treść bez prefiksu „Value error, ”
        text = str(err.get("msg", "")).removeprefix("Value error, ").strip()
        if "email" in text.lower() and "@" in text:
            text = "nieprawidłowy adres e-mail"
        loc = ""
    else:
        text = PL.get(typ)
        text = text.format(**ctx) if text else "nieprawidłowa wartość"
        loc = next((str(x) for x in reversed(err.get("loc", ())) if isinstance(x, str) and x not in
                    ("body", "query", "path", "form")), "")
    label = FIELD.get(loc, "")
    return f"{label}: {text}" if label else (text[:1].upper() + text[1:] if text else "Nieprawidłowe dane")


def messages(errors: list[dict]) -> str:
    out: list[str] = []
    for e in errors:
        m = message(e)
        if m not in out:
            out.append(m)
    return "; ".join(out) or "Nieprawidłowe dane"


def polish(exc: ValidationError) -> str:
    return messages(exc.errors())
