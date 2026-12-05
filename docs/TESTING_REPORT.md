# TESTING_REPORT – raport z testów

| | |
|---|---|
| Data | 2026-12-05 |
| Wersja | archiwum `wyceny-mvp.tar.gz` (2026-12-01), bez zmian w kodzie |
| Środowisko | Linux (kontener), Python 3.12, Node 22.23, SQLite, zależności z `requirements.txt` i `package-lock.json` |

## 1. Testy automatyczne backendu

Polecenie: `cd backend && python -m pytest -q`

**Wynik: 34 passed, 0 failed, 11,8 s.** Ostrzeżenia: 2 (przestarzałe API w bibliotekach `opentelemetry` i `starlette.testclient`, bez wpływu na wynik).

| Plik | Testy | Zakres |
|---|---:|---|
| `tests/test_engine.py` | 20 | silnik: materiały, robocizna, poziomy i warunki, wydajność, narzuty (Kz/Kp/Z), walidacja narzutów, rabat, zaokrąglenia, VAT, ceny stałe, ryczałt, metoda cen jednostkowych, ekipa, brak ceny, spójność sum, kalkulator przewodów i rozdzielnicy |
| `tests/test_api.py` | 13 | logowanie, pełny przepływ projektu, niezmienność wycen po zmianie zestawu, historia cen i snapshot, brak przenoszenia cen między rynkami, import/eksport, blokada usuwania używanego materiału, kosz, szablony i warianty, kalkulatory, uprawnienia podglądu, dashboard i kopia, podgląd zestawu |
| `tests/test_demo_project.py` | 1 | projekt demo zgodny z niezależnym ręcznym przeliczeniem co do grosza (27 725,08 PLN netto, 29 943,09 brutto) |

### Pokrycie linii (pytest-cov)

| Moduł | Pokrycie |
|---|---:|
| `engine/*` | 87–100% (calc 91%) |
| `services/*` | 84–100% |
| `exports/pdf.py` / `xlsx.py` | 84% / 99% |
| `routers/projects.py` | 75% |
| `routers/materials.py` | 71% |
| `routers/library.py` | 67% |
| `routers/settings.py` | 57% |
| **Razem backend** | **82%** |

Nieprzetestowane obszary: większość endpointów ustawień (firma, logo, czynniki, stawki, klienci, dostawcy), edycja użytkowników, część obsługi błędów importu.

## 2. Migracje, build, lint

| Sprawdzenie | Wynik |
|---|---|
| `alembic upgrade head` na pustej bazie SQLite | OK (migracja `12fab7601da0`) |
| `alembic check` (modele vs migracje) | OK – „No new upgrade operations detected” |
| `npm ci` | OK |
| `npm run build` (tsc + vite) | OK, ostrzeżenie: paczka JS 1 183 kB (339 kB gzip) |
| `npx oxlint` | 0 błędów, 5 ostrzeżeń (`set-state-in-effect` ×3, `exhaustive-deps`, `only-export-components`) |
| Testy frontendu | **brak** (nie istnieją) |
| Testy na PostgreSQL | **brak** (testy działają tylko na SQLite, schemat przez `create_all`) |

## 3. Uruchomienie aplikacji i testy celowane

Aplikacja uruchomiona jak w `start.bat`: migracje → `app.seed --demo` → `uvicorn` na 127.0.0.1 z zbudowanym frontendem. Log startu bez błędów i wyjątków.

- `GET /api/health` → `{"ok": true}`; `GET /` → 200 (frontend); `GET /api/projects` bez tokenu → 401; logowanie admina → 200; projekt demo 27 725,08 PLN.

Testy celowane (skrypt `docs/audit/probe.py`, baza tymczasowa) weryfikowały hipotezy z przeglądu kodu:

| # | Hipoteza | Wynik | Wniosek |
|---|---|---|---|
| 1 | Dashboard sumuje waluty | `offers_value = 28725.08` przy 27 725,08 PLN + 1 000,00 EUR | **potwierdzone** (H-03) |
| 2 | Ponownie pobrana oferta różni się od wysłanej | inne bajty, nowa nazwa firmy i warunki, brak sekcji kosztów | **potwierdzone** (H-01) |
| 3 | Podgląd może ujawnić koszty | viewer → 200, „Struktura kosztów” w PDF | **potwierdzone** (H-02) |
| 3b | Podgląd widzi listę użytkowników | 200, 2 rekordy | **potwierdzone** (M-11) |
| 3c | Podgląd pobiera kopię | 403 | poprawne zachowanie |
| 4 | GET projektu zmienia `updated_at` | bez zmiany (sumy nie zmieniły się) | nie potwierdzone: GET zapisuje tylko wtedy, gdy zmienią się sumy (M-16) |
| 5 | Wstrzykiwanie formuł do XLSX | 1 z 1 komórek zapisana jako formuła | **potwierdzone** (M-06) |
| 6 | Brak limitu logowań | 30 × 401, potem udane logowanie | **potwierdzone** (M-14) |
| 7 | Token po zmianie hasła | stary token → 200 | **potwierdzone** (M-14) |
| 8 | Cena stała pomija narzuty kosztowe w marży | koszt 100, cena 120, Kp 50% → marża 20 | **potwierdzone** (M-01) |
| 9 | Sprzęt w innej walucie bez ostrzeżenia | koszt 0,00, ostrzeżeń brak | **potwierdzone** (M-02) |
| 10 | Przeniesienie pozycji między sekcjami | zapis w bazie OK, odpowiedź bez pozycji | **potwierdzone** (M-03) |
| 11 | Blokady SQLite przy współbieżności | 40 równoległych żądań: 40 × 200 | brak problemu |
| 12 | Wydajność | edycja pozycji 125 ms (16 pozycji), lista 200 materiałów 102 ms | akceptowalne na danych demo (M-10 dla skali) |
| 13 | Ilość poza zakresem typu bazy | `1e15` zapisane (SQLite) | **potwierdzone** (H-07, w PostgreSQL będzie 500) |
| 14 | Ujemny współczynnik poziomu | 200, roboczogodziny −0,5 h | **potwierdzone** (M-04) |
| 15 | Odtwarzanie kopii | `POST /api/admin/restore` → 405 | **potwierdzone** brak funkcji (C-02) |

Dodatkowo: daty w odpowiedziach na SQLite bez strefy czasowej (`2026-12-05T13:36:32.345498`) przy zapisie w UTC (M-05).

## 3a. Uzupełnienie (audyt pod SaaS, 2026-12-05)

| Sprawdzenie | Wynik |
|---|---|
| Fizyczny typ kwot w SQLite (`typeof()`) | `REAL`/`INTEGER` zamiast dziesiętnych (MASTER_AUDIT H-09); przy wartości poza zakresem zapis `120000000000000032` zamiast `120000000000000000` |
| Zapis i odczyt `Decimal('123456789.1235')` przez ORM na SQLite | odczyt dokładny (zaokrąglenie do skali kolumny) |
| `pip-audit -r requirements.txt` | brak znanych podatności |
| `npm audit --omit=dev` | `react-router` 6.30: 1 high, 1 moderate (M-20) |
| `npm outdated` / `pip list --outdated` | wersje główne: Mantine 9, React Router 7, Recharts 3; backend tylko poprawki |

## 4. Czego nie testowano

- Uruchomienia na Windows przez `start.bat` (analiza skryptu, nie wykonanie). Karol uruchamia program lokalnie, więc ten wariant działa w praktyce.
- Interfejsu w przeglądarce klik po kliku (sprawdzone build, serwowanie i API, z którego UI korzysta). Ręczny przegląd UI planuję w etapie 5 razem z testami E2E.
- PostgreSQL.
- Obciążenia większego niż 40 równoległych żądań i projektów większych niż demo.

## 5. Regresja

Nie dotyczy (kod nie był zmieniany). Od etapu 1 każdy etap kończy się pełnym przebiegiem testów, testem migracji i uruchomieniem aplikacji z wpisem w tym dokumencie.
