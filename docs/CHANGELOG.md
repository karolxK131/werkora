# Zmiany

## 0.2.0 – etap 3: kartoteki i warunki zatrudnienia (w przeglądzie)

- Kartoteka pracownika: dane podstawowe, stanowisko, zespół, kierownik, okres współpracy, status
  (planowany / aktywny / zakończony), zakończenie współpracy, konto logowania dla pracownika.
- Warunki zatrudnienia z historią od–do (umowa o pracę i zlecenie – D-08): etat, system czasu pracy,
  okres rozliczeniowy, harmonogram; okresy nie mogą się nakładać (ograniczenie EXCLUDE w bazie).
- Wynagrodzenie z historią (stawka godzinowa / miesięczna, waluta, koszt godziny – D-05) widoczne
  i edytowalne tylko przez szefa (D-06); każdy podgląd trafia do dziennika.
- Organizacja: zespoły, stanowiska, harmonogramy pracy (domyślny „Pn–Pt 7:00–15:00”).
- Kierownik widzi tylko swoich ludzi (bezpośrednio lub przez zespół); poza zakresem – 404.
- Frontend: lista i profil pracownika, historia zmian, zakładka wynagrodzenia dla szefa, organizacja.
- Testy: 83 backend, 6 frontend. Odłożone: zdjęcie pracownika i przechowywanie plików (S3).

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
