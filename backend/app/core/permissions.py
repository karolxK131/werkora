"""Role i uprawnienia – jedno miejsce decyzji (API_SPECIFICATION.md §2).

Trasy deklarują wymagane uprawnienie zależnością ``require("...")`` (app.core.security). Trasa bez
deklaracji nie przejdzie testu ``tests/test_permissions.py`` (domyślnie odmowa).

Decyzja Karola D-06 (2026-12-06): stawki i kwoty kosztów widzi wyłącznie szef (OWNER).
Zakres danych (własne / zespół / firma) dochodzi w etapie 3 (``employee_scope``).
"""

from __future__ import annotations

OWNER, ADMIN, MANAGER, EMPLOYEE, ACCOUNTANT = "OWNER", "ADMIN", "MANAGER", "EMPLOYEE", "ACCOUNTANT"
ROLES = (OWNER, ADMIN, MANAGER, EMPLOYEE, ACCOUNTANT)
ROLE_LABELS = {OWNER: "Szef (właściciel)", ADMIN: "Administrator", MANAGER: "Kierownik",
               EMPLOYEE: "Pracownik", ACCOUNTANT: "Księgowość"}

_ALL = frozenset(ROLES)
PERMISSIONS: dict[str, frozenset[str]] = {
    "authenticated": _ALL,                                   # każdy zalogowany (własne konto, słowniki)
    "timesheet.approve": frozenset({OWNER, ADMIN, MANAGER}),
    "period.lock": frozenset({OWNER, ADMIN}),
    "employee.manage": frozenset({OWNER, ADMIN}),
    "pay.view": frozenset({OWNER}),                          # D-06
    "pay.manage": frozenset({OWNER}),                        # D-06
    "cost.view": frozenset({OWNER}),                         # D-06: kwoty kosztów
    "leave.approve": frozenset({OWNER, ADMIN, MANAGER}),
    "leave.record": frozenset({OWNER, ADMIN, ACCOUNTANT}),
    "records.confirm": frozenset({OWNER, ADMIN, ACCOUNTANT}),
    "documents.manage": frozenset({OWNER, ADMIN, ACCOUNTANT}),   # DP1; umowy i aneksy tylko z pay.view (DP2)
    "documents.deadlines": frozenset({OWNER, ADMIN, ACCOUNTANT, MANAGER}),  # DP2: kierownik – terminy zespołu
    "project.manage": frozenset({OWNER, ADMIN, MANAGER}),
    "report.export": _ALL,
    "user.manage": frozenset({OWNER, ADMIN}),
    "settings.manage": frozenset({OWNER, ADMIN}),
    "owner": frozenset({OWNER}),
}

# Role, które może nadać dana rola (ADMIN nie nadaje roli OWNER ani nie zmienia szefa).
ASSIGNABLE_ROLES: dict[str, frozenset[str]] = {
    OWNER: frozenset({ADMIN, MANAGER, EMPLOYEE, ACCOUNTANT}),
    ADMIN: frozenset({ADMIN, MANAGER, EMPLOYEE, ACCOUNTANT}),
}


def allowed(role: str | None, perm: str) -> bool:
    return role is not None and role in PERMISSIONS[perm]


def permissions_of(role: str) -> list[str]:
    return sorted(p for p, roles in PERMISSIONS.items() if role in roles)
