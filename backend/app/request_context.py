"""Adres IP i przeglądarka bieżącego żądania – do dziennika zdarzeń bezpieczeństwa (E7-04a).

Ustawiane przez warstwę pośrednią (http_security.install_limits) dla każdego żądania /api/. Poza żądaniem
(polecenia operatora, testy jednostkowe) – puste.
"""
from contextvars import ContextVar

_meta: ContextVar[tuple[str, str]] = ContextVar("wyceny_request_meta", default=("", ""))


def set_meta(ip: str, user_agent: str):
    return _meta.set((ip[:64], user_agent[:200]))


def reset_meta(token) -> None:
    _meta.reset(token)


def meta() -> tuple[str, str]:
    return _meta.get()
