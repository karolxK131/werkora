# Zmiany

## 0.1.0 – etap 2: fundament (w przeglądzie)

- Struktura modułów backendu (`core`, `identity`, `org`, `currency`): modele / schematy / serwisy / routery.
- Konta i sesje przeniesione z programu wyceny: cookie HttpOnly + CSRF, limit prób logowania, polityka haseł,
  wymuszona zmiana hasła startowego, „wyloguj wszędzie”, zakończenie sesji po zmianie roli lub hasła.
- Role OWNER / ADMIN / MANAGER / EMPLOYEE / ACCOUNTANT w jednym miejscu (`app/core/permissions.py`);
  stawki i koszty tylko dla szefa (D-06); jeden szef w firmie, przekazanie roli szefa.
- Firma i ustawienia (pora nocna, okres rozliczeniowy, limit nadgodzin), `company_id` w tabelach danych (ADR-02).
- Święta ustawowe generowane do tabeli (z Wigilią od 2025 r.), słownik walut ISO 4217.
- Dziennik zdarzeń, migracje Alembic jako osobny krok (`python -m app.migrate`), `python -m app.setup`.
- Frontend: logowanie, układ mobile-first, użytkownicy, ustawienia firmy, moje konto, tryb ciemny.
- Testy: 43 backend (w tym macierz trasa × rola), 4 frontend; CI (ruff, pytest na PostgreSQL, migracje
  upgrade/check/downgrade, oxlint, Vitest, build, pip-audit, npm audit, obraz Docker).
