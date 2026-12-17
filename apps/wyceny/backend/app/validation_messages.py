"""Komunikaty błędów walidacji żądań po polsku (z nazwą pola), zamiast angielskiego „Input should be…”.

Zwracamy jeden czytelny tekst w ``detail`` (interfejs wyświetla go bez zmian)."""

from __future__ import annotations

FIELDS = {
    "name": "Nazwa", "code": "Kod", "unit": "Jednostka", "quantity": "Ilość", "quantity_formula": "Wzór ilości",
    "email": "E-mail", "phone": "Telefon", "tax_id": "NIP", "website": "Strona WWW", "address": "Adres",
    "bank_account": "Numer rachunku", "contact_person": "Osoba kontaktowa", "contact": "Kontakt",
    "discount_pct": "Rabat (%)", "vat_rate": "VAT (%)", "modules": "Moduły", "country": "Kraj",
    "currency": "Waluta", "area_m2": "Powierzchnia (m²)", "floors": "Liczba kondygnacji", "deadline": "Termin",
    "unit_cost": "Cena jednostkowa", "fixed_unit_price": "Cena jednostkowa (ręczna)", "labor_hours": "Rbh / jedn.",
    "norm_hours": "Norma godzin", "hourly_rate": "Stawka godzinowa", "multiplier": "Współczynnik",
    "waste_pct": "Odpad (%)", "qty_per_unit": "Ilość na jednostkę", "purchase_price": "Cena zakupu",
    "list_price": "Cena katalogowa", "sell_price": "Cena sprzedaży", "pct": "Procent", "reserve_pct": "Rezerwa (%)",
    "rows": "Liczba rzędów", "modules_per_row": "Modułów w rzędzie", "route_length": "Długość trasy",
    "crew_size": "Liczba osób w ekipie", "hours_per_day": "Godzin dziennie", "productivity": "Wydajność",
    "deadline_days": "Termin (dni)", "offer_validity_days": "Ważność oferty (dni)",
    "project_number_prefix": "Prefiks numeru", "offer_footer": "Stopka oferty", "payment_terms": "Warunki płatności",
    "warranty_terms": "Gwarancja", "exclusions": "Wyłączenia", "signature_name": "Podpis", "offer_color": "Kolor oferty",
    "lump_sum_net": "Kwota ryczałtu", "variant_name": "Nazwa wariantu", "reason": "Powód", "label": "Etykieta",
    "section_id": "Sekcja", "source_id": "Źródło pozycji", "description": "Opis", "notes": "Uwagi",
}

TYPES = {
    "missing": "to pole jest wymagane",
    "string_too_short": "tekst jest za krótki",
    "string_too_long": "tekst jest za długi (maks. {max_length} znaków)",
    "string_pattern_mismatch": "niedozwolony format",
    "decimal_parsing": "podaj poprawną liczbę",
    "decimal_type": "podaj poprawną liczbę",
    "decimal_max_digits": "za dużo cyfr",
    "decimal_max_places": "za dużo miejsc po przecinku",
    "decimal_whole_digits": "za dużo cyfr",
    "int_parsing": "podaj liczbę całkowitą",
    "int_type": "podaj liczbę całkowitą",
    "int_from_float": "podaj liczbę całkowitą",
    "float_parsing": "podaj poprawną liczbę",
    "bool_parsing": "podaj wartość tak/nie",
    "date_parsing": "niepoprawna data (RRRR-MM-DD)",
    "date_from_datetime_parsing": "niepoprawna data (RRRR-MM-DD)",
    "date_type": "niepoprawna data (RRRR-MM-DD)",
    "datetime_parsing": "niepoprawna data i godzina",
    "literal_error": "niedozwolona wartość",
    "enum": "niedozwolona wartość",
    "list_type": "oczekiwano listy",
    "too_long": "za dużo elementów (maks. {max_length})",
    "too_short": "za mało elementów",
    "dict_type": "niepoprawna wartość",
    "json_invalid": "niepoprawny JSON",
    "model_attributes_type": "niepoprawne dane",
    "string_type": "podaj tekst",
    "none_required": "niepoprawna wartość",
}

CONSTRAINTS = {
    "greater_than": "wartość musi być większa niż {gt}",
    "greater_than_equal": "wartość musi wynosić co najmniej {ge}",
    "less_than": "wartość musi być mniejsza niż {lt}",
    "less_than_equal": "wartość nie może przekraczać {le}",
}


def _fmt(tpl: str, ctx: dict) -> str:
    try:
        return tpl.format(**{k: (str(v) if v is not None else "") for k, v in (ctx or {}).items()})
    except (KeyError, IndexError):
        return tpl


def polish_detail(errors: list[dict]) -> str:
    out: list[str] = []
    for e in errors[:6]:
        loc = [str(x) for x in e.get("loc", ()) if x not in ("body", "query", "path")]
        field = next((FIELDS[x] for x in reversed(loc) if x in FIELDS), None) or (loc[-1] if loc else "")
        typ = e.get("type", "")
        if typ == "value_error":  # nasze walidatory (ValueError z komunikatem po polsku)
            msg = str(e.get("msg", "")).removeprefix("Value error, ")
        elif typ in CONSTRAINTS:
            msg = _fmt(CONSTRAINTS[typ], e.get("ctx") or {})
        elif typ in TYPES:
            msg = _fmt(TYPES[typ], e.get("ctx") or {})
        else:
            msg = "niepoprawna wartość"
        out.append(f"{field}: {msg}" if field else msg)
    more = f" (i {len(errors) - 6} więcej)" if len(errors) > 6 else ""
    return "Popraw dane – " + "; ".join(out) + more
