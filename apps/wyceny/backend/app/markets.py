"""Rynki dostępne dla użytkowników (E1-07, D-02 a, W-1).

Rynek DE i waluta EUR są wyłączone flagą ENABLED_MARKETS (domyślnie tylko PL). Kod i dane
DE/EUR zostają w systemie: nic nie jest usuwane, istniejące projekty DE można otworzyć,
ale nie da się tworzyć nowych pozycji na wyłączonym rynku ani w jego walucie.
"""

from __future__ import annotations

from fastapi import HTTPException

from .config import settings

MARKET_CURRENCY = {"PL": "PLN", "DE": "EUR"}
MARKET_LANGUAGE = {"PL": "pl", "DE": "de"}
# Waluta raportów zbiorczych (dashboard). Sumy nigdy nie łączą różnych walut (H-03).
REPORT_CURRENCY = "PLN"


def enabled_markets() -> tuple[str, ...]:
    return settings.enabled_markets


def enabled_currencies() -> tuple[str, ...]:
    return tuple(MARKET_CURRENCY[m] for m in settings.enabled_markets)


def enabled_languages() -> tuple[str, ...]:
    return tuple(MARKET_LANGUAGE[m] for m in settings.enabled_markets)


def require_market(code: str | None) -> None:
    if (code or "PL") not in settings.enabled_markets:
        raise HTTPException(422, f"Rynek {code} jest wyłączony w tej instalacji (ENABLED_MARKETS)")


def require_currency(code: str | None) -> None:
    if code is not None and code not in enabled_currencies():
        raise HTTPException(422, f"Waluta {code} jest wyłączona w tej instalacji (dostępne: "
                                 f"{', '.join(enabled_currencies())})")


def require_language(code: str | None) -> None:
    if code is not None and code not in enabled_languages():
        raise HTTPException(422, f"Język oferty {code} jest wyłączony w tej instalacji")


def app_config() -> dict:
    return {"enabled_markets": list(enabled_markets()), "currencies": list(enabled_currencies()),
            "offer_languages": list(enabled_languages()), "report_currency": REPORT_CURRENCY}
