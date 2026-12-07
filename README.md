# Kadry i czas pracy

System zarządzania pracownikami, ewidencją czasu pracy, urlopami, projektami i kosztami (rynek PL, jedna firma, ręczne karty czasu, wielowalutowość). Nie jest programem płacowym.

- Backend: Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL (tylko – ADR-03).
- Frontend: React 19 + TypeScript, Vite, Mantine 7, React Query (mobile-first).
- Projekt i decyzje: [`docs/`](docs/) – zacznij od [`docs/ANALIZA_I_REKOMENDACJE.md`](docs/ANALIZA_I_REKOMENDACJE.md).
- Instrukcje dla użytkowników: [`docs/INSTRUKCJA_PRACOWNIKA.md`](docs/INSTRUKCJA_PRACOWNIKA.md) i [`docs/INSTRUKCJA_PRZELOZONEGO.md`](docs/INSTRUKCJA_PRZELOZONEGO.md).

## Stan

| Etap | Zakres | Status |
|---|---|---|
| 1 | Audyt programu wyceny, architektura, projekt bazy i API | zakończony |
| 2 | Fundament: konta, role, sesje, firma, święta, waluty, migracje, CI, Docker | w przeglądzie |
| 3 | Kartoteki pracowników i warunki zatrudnienia | w przeglądzie |
| 4a | Tygodniowe karty czasu i zatwierdzanie | w przeglądzie |
| 4b | Czas pracy przypisany do projektów | w przeglądzie |
| 4c | Blokada miesiąca, miesięczna ewidencja (PDF/XLSX), przypomnienia | w przeglądzie |
| 5 | Urlopy i nieobecności | w przeglądzie |
| 6a | Zadania w projektach | w przeglądzie |
| 7 | Wielowalutowość i koszty pracy | w przeglądzie |
| 8a | Pulpit szefa i kadr (podstawowe raporty) | w przeglądzie |
| 9a | Testy E2E i przegląd bezpieczeństwa | w przeglądzie |
| 9b | Wdrożenie na VPS (Docker, HTTPS, kopie) | w przeglądzie |

## Development

```bash
# Baza: własny PostgreSQL albo `docker compose up -d db` (wymaga .env z POSTGRES_PASSWORD)
cd backend
cp .env.example .env                       # uzupełnij SECRET_KEY i DATABASE_URL
pip install -r requirements-dev.txt
python -m app.migrate                      # schemat – osobny krok, aplikacja go nie zmienia
python -m app.setup --company "Moja firma" --owner-email szef@firma.pl --owner-name "Imię Nazwisko"
uvicorn app.main:app --reload              # http://localhost:8000/api/docs

cd ../frontend
npm install
npm run dev                                # http://localhost:5173 (proxy /api → :8000)
```

`app.setup` wypisuje losowe hasło startowe szefa (raz); przy pierwszym logowaniu program wymusza jego zmianę.

## Testy

```bash
cd backend && ruff check . && python -m pytest       # PostgreSQL: DATABASE_URL (domyślnie localhost/kadry_test)
cd frontend && npm run lint && npm test && npm run build
cd e2e && npm ci && npx playwright install chromium && npx playwright test   # baza kadry_e2e (E2E_DATABASE_URL), frontend zbudowany
```

`tests/test_permissions.py` sprawdza, że każda trasa API deklaruje uprawnienie i że macierz trasa × rola zgadza się z `app/core/permissions.py`.

## Uruchomienie w Dockerze

Opis w nagłówku [`docker-compose.yml`](docker-compose.yml). Hosting produkcyjny – decyzja odłożona (D-04).

## Role

| Rola | Zakres |
|---|---|
| Szef (OWNER) | wszystko, jako jedyny widzi stawki i koszty (D-06) |
| Administrator | użytkownicy, ustawienia, kartoteki, zatwierdzanie, blokady okresów |
| Kierownik | swój zespół: zatwierdzanie kart i urlopów, projekty – bez stawek |
| Pracownik | własne dane, karta czasu, urlopy, zadania |
| Księgowość | ewidencja, nieobecności, raporty – bez stawek |
