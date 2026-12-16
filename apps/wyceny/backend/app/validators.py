"""Walidacja pól kontaktowych i firmowych (e-mail, telefon, NIP, strona WWW, rachunek) – wspólna dla klientów,
dostawców, ustawień firmy i klienta zakładanego razem z projektem. Pole puste jest zawsze dozwolone."""

from __future__ import annotations

import re

_EMAIL = re.compile(r"^[^@\s,;<>()\[\]\\]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,}$")
_PHONE = re.compile(r"^\+?[0-9][0-9 ().\-/]{4,24}$")
_WEBSITE = re.compile(r"^(?:https?://)?(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}(?::\d{2,5})?(?:[/?#]\S*)?$")
_VAT_EU = re.compile(r"^[A-Z]{2}[A-Z0-9]{2,12}$")
_IBAN = re.compile(r"^[A-Z]{2}\d{2}[A-Z0-9]{10,30}$")


def email(v: str | None) -> str | None:
    v = (v or "").strip()
    if v and (len(v) > 200 or not _EMAIL.match(v)):
        raise ValueError("Niepoprawny adres e-mail (np. biuro@firma.pl)")
    return v


def phone(v: str | None) -> str | None:
    v = (v or "").strip()
    if v and not _PHONE.match(v):
        raise ValueError("Niepoprawny numer telefonu (cyfry, spacje, myślniki, opcjonalnie + na początku)")
    return v


def website(v: str | None) -> str | None:
    v = (v or "").strip()
    if v and (len(v) > 200 or not _WEBSITE.match(v)):
        raise ValueError("Niepoprawny adres strony (np. https://firma.pl)")
    return v


def nip_ok(digits: str) -> bool:
    if len(digits) != 10 or not digits.isdigit():
        return False
    w = (6, 5, 7, 2, 3, 4, 5, 6, 7)
    s = sum(int(a) * b for a, b in zip(digits, w)) % 11
    return s != 10 and s == int(digits[9])


def tax_id(v: str | None) -> str | None:
    """Polski NIP (10 cyfr, suma kontrolna; myślniki i spacje dozwolone, opcjonalny prefiks PL) albo unijny numer VAT
    (np. DE123456789). Inne wartości (np. „123”) są odrzucane."""
    v = (v or "").strip()
    if not v:
        return v
    compact = re.sub(r"[\s-]", "", v).upper()
    body = compact[2:] if compact.startswith("PL") else compact
    if body.isdigit():
        if not nip_ok(body):
            raise ValueError("Niepoprawny NIP (10 cyfr i poprawna suma kontrolna)")
        return v
    if _VAT_EU.match(compact) and not compact.startswith("PL"):
        return v
    raise ValueError("Niepoprawny NIP / numer VAT (np. 526-025-02-74 albo DE123456789)")


def bank_account(v: str | None) -> str | None:
    v = (v or "").strip()
    if not v:
        return v
    compact = re.sub(r"[\s-]", "", v).upper()
    if compact.isdigit() and len(compact) == 26:  # krajowy numer rachunku (NRB)
        return v
    if _IBAN.match(compact):
        return v
    raise ValueError("Niepoprawny numer rachunku (26 cyfr albo IBAN, np. PL61 1090 1014 0000 0712 1981 2874)")


def name(v: str | None) -> str | None:
    v = (v or "").strip()
    if not v:
        raise ValueError("Nazwa nie może być pusta")
    return v
