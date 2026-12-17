"""Uprawnienia ról w firmie – jedno miejsce decyzji (etap 4, E4-05; D-03 a; EMPLOYEE_ROLE_SECURITY_SPEC.md).

Role w firmie: owner, admin, estimator, employee. Trasy deklarują wymagane uprawnienie zależnością
``require(perm)`` (``auth.editor`` = ``require("edit")``, ``auth.admin`` = ``require("manage")``).

Rola **employee** (tylko podgląd, bez kosztów) działa na zasadzie „domyślnie odmowa”:

* dostępne są WYŁĄCZNIE trasy z ``EMPLOYEE_ROUTES`` – każda inna (także nowa, dopisana w przyszłości)
  zwraca 403, zanim wykona się kod trasy;
* odpowiedź JSON takiej trasy przechodzi przez listę DOZWOLONYCH pól (allowlist) – pole, którego nie ma
  na liście, nie trafia do odpowiedzi (nowe pole kosztowe dodane w kodzie nie „wycieknie”).

Ukrycie kolumn w interfejsie jest tylko wygodą – ochroną jest ten moduł (zasada Karola: „ukrycie elementów
interfejsu nie jest wystarczającym zabezpieczeniem”).
"""

from __future__ import annotations

from typing import Any

ROLES = ("owner", "admin", "estimator", "employee", "member", "monter")  # member: bez Wycen (app/platform.py)

PERMISSIONS: dict[str, frozenset[str]] = {
    "view": frozenset(ROLES),                              # podgląd (dla employee – tylko EMPLOYEE_ROUTES)
    "costs": frozenset({"owner", "admin", "estimator"}),   # koszty, ceny zakupu, stawki, narzuty, marże
    "edit": frozenset({"owner", "admin", "estimator"}),    # zmiany projektów i biblioteki
    "manage": frozenset({"owner", "admin"}),               # ustawienia firmy, użytkownicy, dziennik, eksport
    "owner": frozenset({"owner"}),                         # przekazanie firmy (E4-06)
}


def allowed(role: str | None, perm: str) -> bool:
    return role is not None and role in PERMISSIONS[perm]


# ---------------- employee: trasy i dozwolone pola ----------------

PASS = "pass"  # odpowiedź bez danych kosztowych z definicji (słowniki, konto, plik PDF/logo)

_CLIENT = {k: True for k in ("id", "name", "contact_person", "email", "phone", "address", "tax_id", "notes",
                             "anonymized_at")}
_PROJECT_BASE = {k: True for k in (
    "id", "number", "name", "client_id", "investment_address", "object_type", "installation_type", "area_m2",
    "floors", "country", "currency", "vat_rate", "deadline", "status", "responsible_id", "notes", "method",
    "lump_sum_net", "default_level", "conditions", "crew_size", "hours_per_day", "productivity", "deadline_days",
    "offer_language", "execution_time", "payment_terms", "warranty_terms", "exclusions", "offer_notes",
    "scope_description", "variant_group", "variant_name", "based_on_id", "total_net", "total_gross", "total_hours",
    "deleted_at", "is_demo", "created_at", "updated_at", "client_name", "rev")}
_COMPONENT = {k: True for k in ("id", "item_id", "sort", "kind", "name", "unit", "qty_per_unit", "norm_hours",
                                "trade_name", "catalog_no")}
_ITEM = {**{k: True for k in (
    "id", "section_id", "sort", "name", "unit", "quantity", "quantity_formula", "pricing_mode", "fixed_unit_price",
    "difficulty_level", "conditions", "inherit_conditions", "source_type", "source_id", "source_code",
    "source_version", "description", "notes", "building", "floor", "room", "stage", "drawing", "created_at",
    "updated_at")}, "components": _COMPONENT}
_SECTION = {**{k: True for k in ("id", "project_id", "name", "sort", "difficulty_level", "conditions")},
            "items": _ITEM}
_CALC_ITEM = {k: True for k in ("id", "name", "unit", "quantity", "labor_hours", "unit_price", "value",
                                "pricing_mode")}
_CALC = {"sections": {"id": True, "name": True, "labor_hours": True, "value": True, "items": _CALC_ITEM},
         **{k: True for k in ("calculated_net", "rounding_diff", "lump_sum_adjustment", "fixed_adjustment", "net", "vat_rate", "vat",
                              "gross", "labor_hours", "duration_days", "workers_for_deadline")}}
PROJECT_VIEW = {**_PROJECT_BASE, "client": _CLIENT, "sections": _SECTION, "calculation": _CALC}
MATERIAL_VIEW = {k: True for k in (
    "id", "code", "name", "category_id", "unit", "manufacturer_id", "catalog_no", "ean", "image_url", "vat_rate",
    "attributes", "modules", "description", "archived", "is_demo", "catalog_ref", "created_at", "updated_at",
    "category", "manufacturer")}
# Oferty i panel dla pracownika bez kwot (1.2, D-W6): wartości ofert, przychód i sprzedaż firmy to dane
# kierownicze – pracownik widzi liczby i statusy, ale nie kwoty (ceny w obrębie projektu: U-4, bez zmian).
OFFER_VIEW = {k: True for k in ("id", "project_id", "version_id", "number", "kind", "language", "currency",
                                "issued_at", "valid_until", "project_name", "project_number",
                                "project_status", "sha256", "reconstructed", "superseded", "project_in_trash")}
DASHBOARD_VIEW = {**{k: True for k in (
    "projects_total", "current_estimates", "sent_offers", "accepted", "rejected", "awaiting",
    "win_rate_pct", "decided_rate_pct", "by_status", "currency", "currencies", "excluded_other_currency", "note")},
    "monthly": {"month": True, "count": True, "accepted": True},
    "recent_projects": {k: True for k in ("id", "number", "name", "status", "client_name", "currency",
                                          "updated_at")},
    "recent_offers": OFFER_VIEW}
ASSEMBLY_VIEW = {**{k: True for k in (
    "id", "code", "name", "category", "unit", "description", "tools", "version", "archived", "is_demo", "catalog_ref",
    "created_at", "updated_at")},
    "materials": {k: True for k in ("id", "material_id", "code", "name", "unit", "quantity", "waste_pct", "archived")},
    "labor": {k: True for k in ("id", "labor_norm_id", "code", "name", "unit", "quantity", "norm_hours",
                                "trade_name")},
    "equipment": {k: True for k in ("id", "name", "unit", "quantity")}}  # bez unit_cost / currency
COMPANY_VIEW = {k: True for k in (
    "id", "name", "address", "tax_id", "email", "phone", "website", "bank_account", "logo_mime", "offer_color",
    "offer_validity_days", "payment_terms", "warranty_terms", "exclusions", "offer_footer", "signature_name",
    "has_logo")}

EMPLOYEE_ROUTES: dict[tuple[str, str], Any] = {
    # konto i sesja
    ("GET", "/api/auth/me"): PASS,
    ("PATCH", "/api/auth/me"): PASS,  # własne imię i nazwisko (Moje konto)
    ("GET", "/api/platform/me"): PASS,  # Werkora: moduły w przełączniku (bez kosztów)
    # Werkora: plany Projektowania (monter z rolą w Projektowaniu) – bez danych kosztowych
    ("GET", "/api/platform/plans"): PASS,
    ("GET", "/api/platform/plans/{uid}"): PASS,
    ("PUT", "/api/platform/plans/{uid}"): PASS,
    ("DELETE", "/api/platform/plans/{uid}"): PASS,
    ("POST", "/api/auth/change-password"): PASS,
    ("POST", "/api/session/tenant"): PASS,
    ("POST", "/api/auth/logout"): PASS,
    ("POST", "/api/auth/logout-all"): PASS,
    # logowanie dwuskładnikowe i ostatnie logowania (E7-07, E7-04a) – dane konta, bez kosztów
    ("POST", "/api/auth/mfa/verify"): PASS,
    ("GET", "/api/auth/mfa"): PASS,
    ("POST", "/api/auth/mfa/setup"): PASS,
    ("POST", "/api/auth/mfa/enable"): PASS,
    ("POST", "/api/auth/mfa/disable"): PASS,
    ("POST", "/api/auth/mfa/recovery-codes"): PASS,
    ("GET", "/api/auth/logins"): PASS,
    ("GET", "/api/auth/sessions"): PASS,
    ("POST", "/api/auth/sessions/{sid}/end"): PASS,
    ("POST", "/api/auth/account/delete"): PASS,  # E7-04d: usunięcie własnego konta
    ("GET", "/api/tenant/deletions"): PASS,
    # słowniki bez kwot
    ("GET", "/api/markets"): PASS,
    ("GET", "/api/app-config"): PASS,
    ("GET", "/api/project-statuses"): PASS,
    ("GET", "/api/difficulty-factors"): PASS,
    ("GET", "/api/material-categories"): PASS,
    ("GET", "/api/manufacturers"): PASS,
    ("GET", "/api/clients"): PASS,
    ("GET", "/api/templates"): PASS,          # kody zestawów i ilości
    ("GET", "/api/labor-norms"): PASS,        # roboczogodziny (dozwolone), bez stawek
    ("GET", "/api/assemblies"): ASSEMBLY_VIEW,  # skład: ilości, odpady, normy – sprzęt bez kosztu
    ("GET", "/api/assemblies/{aid}"): ASSEMBLY_VIEW,
    ("GET", "/api/assemblies/{aid}/usage"): PASS,
    ("GET", "/api/settings/company/logo"): PASS,
    ("GET", "/api/offers/{oid}/pdf"): PASS,   # PDF klienta; rozbicie kosztów blokuje trasa (E1-06)
    # dane z kwotami – tylko pola z listy
    ("GET", "/api/settings/company"): COMPANY_VIEW,
    ("GET", "/api/materials"): {"total": True, "items": MATERIAL_VIEW},
    ("GET", "/api/materials/{mid}"): MATERIAL_VIEW,
    ("GET", "/api/projects"): {k: v for k, v in _PROJECT_BASE.items()},
    ("GET", "/api/projects/{pid}"): PROJECT_VIEW,
    ("GET", "/api/projects/{pid}/variants"): {k: True for k in ("id", "number", "name", "variant_name", "net",
                                                                "gross", "labor_hours")},
    ("GET", "/api/offers"): OFFER_VIEW,
    ("GET", "/api/dashboard"): DASHBOARD_VIEW,
    # raporty z budowy (Werkora): pracownik wysyła zużyty materiał i godziny; te trasy nie zwracają kosztów
    ("GET", "/api/site-reports/form"): PASS,
    ("POST", "/api/site-reports"): PASS,
    ("GET", "/api/site-reports/mine"): PASS,
}

# Monter (D-W6): tylko raport z budowy – formularz (zlecenia: numer, nazwa, adres; bez klientów i kwot), wysłanie
# raportu, własne raporty, wyszukiwanie materiału po nazwie (bez cen) i konto. Wszystko inne – 403.
MONTER_FORM_VIEW = {"sites": {k: True for k in ("id", "number", "name", "address", "status")},
                    "trades": True, "workers": True, "me": True}
_MONTER_ACCOUNT = ("/api/auth/me", "/api/platform/me", "/api/auth/change-password", "/api/session/tenant",
                   "/api/auth/logout", "/api/auth/logout-all", "/api/auth/mfa/verify", "/api/auth/mfa",
                   "/api/auth/mfa/setup", "/api/auth/mfa/enable", "/api/auth/mfa/disable",
                   "/api/auth/mfa/recovery-codes", "/api/auth/logins", "/api/auth/sessions",
                   "/api/auth/sessions/{sid}/end", "/api/auth/account/delete", "/api/tenant/deletions",
                   "/api/app-config", "/api/platform/plans", "/api/platform/plans/{uid}")
MONTER_ROUTES: dict[tuple[str, str], Any] = {
    **{(m, p): v for (m, p), v in EMPLOYEE_ROUTES.items() if p in _MONTER_ACCOUNT},
    ("GET", "/api/site-reports/form"): MONTER_FORM_VIEW,
    ("POST", "/api/site-reports"): PASS,
    ("GET", "/api/site-reports/mine"): PASS,
    ("GET", "/api/materials"): {"total": True, "items": MATERIAL_VIEW},  # nazwa/jednostka do raportu, bez cen
}

# Klucze, które NIGDY nie mogą pojawić się w odpowiedzi dla employee (sprawdzane w testach generowanych).
FORBIDDEN_KEYS = frozenset({
    "purchase_price", "list_price", "sell_price", "current_prices", "prices", "price_history", "comparison",
    "discount_pct", "unit_cost", "cost", "costs", "direct_cost", "cost_total", "total_cost", "hourly_rate",
    "surcharges", "default_surcharges", "margin", "margin_pct", "markup_pct", "total_margin", "estimated_margin",
    "estimated_revenue", "lines", "explanation", "supplier_name", "price_date", "price_missing", "price_is_demo",
})


def apply_view(spec: Any, value: Any) -> Any:
    """Zostawia w ``value`` tylko pola opisane w ``spec`` (słownik pól; True = wartość bez zmian).
    Lista – spec stosowany do każdego elementu."""
    if spec is True or spec == PASS:
        return value
    if isinstance(value, list):
        return [apply_view(spec, v) for v in value]
    if isinstance(value, dict):
        return {k: apply_view(s, value[k]) for k, s in spec.items() if k in value}
    return None  # wartość prosta tam, gdzie spec oczekiwał obiektu – nie przepuszczamy
