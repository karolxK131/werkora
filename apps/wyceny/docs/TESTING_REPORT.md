# TESTING_REPORT – raport z testów

| | |
|---|---|
| Data | 2026-12-05 (etap 0: §1–5; etap 1 i przegląd końcowy: §6) |
| Wersja | §1–5: archiwum `wyceny-mvp.tar.gz` (0.1.0); §6: gałąź `etap-1` |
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

## 6. Etap 1 i przegląd końcowy (2026-12-05, gałąź `etap-1`)

### 6.1 Testy automatyczne

Backend: **143 passed, 1 skipped** (po dodaniu syntetycznych kosztorysów S02–S13; wcześniej 129) (pominięty: kosztorysy Karola – brak danych, D-14), pokrycie 85%
(było 82%). Frontend (Vitest): **7 passed**. CI (GitHub Actions) zielone na każdym commicie gałęzi.

| Plik | Testy | Zakres |
|---|---:|---|
| `test_engine.py`, `test_demo_project.py`, `test_api.py` | 34 | testy z 0.1.0 (dostosowane: hasło testowe, nowy token po zmianie hasła, flaga DE w testach rynku DE) |
| `test_golden.py` | 9 | 8 przypadków złotych z wersji 0.1.0 – wynik co do grosza |
| `test_reference.py` | 18 | format kosztorysów referencyjnych, szablon XLSX → JSON, przykład S01 i 12 syntetycznych S02–S13 (fikcyjne ceny, rachunek kontrolny bez silnika, `docs/reference-cases/RAPORT_SYNTETYCZNY.md`), aktualność JSON i XLSX; przypadki Karola – pominięte do czasu dostarczenia |
| `test_upgrade.py` | 1 | prawdziwa baza 0.1.0 → kopia → migracje → `alembic check` → sumy i przeliczenie bez zmian → odtworzenie kopii |
| `test_migrate.py` | 8 | jedna głowa, pusta baza, kopia przed migracją, idempotencja, blokada równoczesnej migracji, odmowa przy nieznanej wersji, aplikacja nie migruje, `SCHEMA_CHECK=strict`, `/api/health` |
| `test_backup.py` | 7 | kopia → zniszczenie → odtworzenie = identyczny stan, uszkodzona kopia, brak manifestu, rotacja, CLI |
| `test_passwords.py`, `test_setup_local.py` | 10 | wymuszona zmiana hasła, reguły haseł, unieważnianie sesji (zmiana/reset hasła, zmiana roli), hasło startowe nie trafia na wyjście/log, usuwanie pliku z hasłem, `.env` z losowym kluczem |
| `test_config.py` | 21 | walidacja konfiguracji, parser `.env` (znaki specjalne, `=`, komentarze, cudzysłowy, puste wartości, błędne linie, priorytet środowiska) |
| `test_production_db.py` | 4 | D-07 b: brak DEMO, example.com i stałego hasła w produkcji; SQLite odrzucony |
| `test_markets.py`, `test_roles.py`, `test_timestamps.py`, `test_validation.py`, `test_export_safety.py`, `test_missing_prices.py`, `test_cleanup.py` | 31 | E1-06…E1-15 |
| `test_e2e_flow.py` | 1 | pełny przepływ przez API: logowanie, zmiana hasła, projekt, pozycje, kalkulacja, zapis, PDF, XLSX, ponowne otwarcie |

Inne: `alembic upgrade`/`downgrade -1`/`check` dla obu nowych migracji, `pip-audit` 0, `npm audit` 0,
build i oxlint (ostrzeżenia tylko z kodu 0.1.0).

### 6.2 Testy ręczne / ćwiczenia

- Serwer na zaktualizowanej bazie 0.1.0: logowanie `Admin12345` → 403 do czasu zmiany → zmiana →
  dashboard 27 725,08 PLN, daty z `+00:00`, SPA 200.
- Symulacja `start.bat` (te same polecenia na Linuksie): nowa instalacja, drugi start, aktualizacja bazy
  0.1.0; hasło startowe nie występuje w `start.log`.
- Ćwiczenie odtworzenia kopii w osobnej lokalizacji z uruchomieniem aplikacji: wszystkie kroki OK
  (BACKUP_AND_RECOVERY.md §2).

### 6.3 Ocena pokrycia przepływów użytkownika

Pokryte testami API: logowanie i zmiana hasła, projekt (nowy, z szablonu, z projektu, duplikat,
warianty), pozycje (zestaw, materiał, robocizna, ręczna, formuły), kalkulacja, zapis ustawień, oferta
PDF (tworzenie i ponowne pobranie), eksport XLSX/CSV, import, wersje, kopie. **Niepokryte:**
interfejs w przeglądarce (poza 7 testami komponentów) – w tym wpisywanie danych w formularzach,
nawigacja i pobieranie plików z UI.

### 6.4 Plan testów E2E w przeglądarce (do wdrożenia, propozycja: etap 4–5)

Narzędzie: Playwright (Chromium), uruchamiany w CI na zbudowanym frontendzie i backendzie z bazą
testową tworzoną przez `app.migrate` + `app.seed --demo` (osobna baza na przebieg).

| # | Scenariusz | Sprawdzenia |
|---|---|---|
| 1 | Logowanie | błędne hasło – komunikat; poprawne – panel główny |
| 2 | Wymuszona zmiana hasła | ekran zmiany, różne hasła – błąd, słabe hasło – komunikat serwera, sukces – panel; stara sesja w drugiej karcie – wylogowana |
| 3 | Nowy projekt | kreator: klient, sekcje domyślne; numer projektu |
| 4 | Dodanie pozycji | zestaw z biblioteki, formuła `4*3`, pozycja ręczna; sumy w nagłówku |
| 5 | Kalkulacja | zmiana narzutu i VAT → netto/VAT/brutto zgodne z API |
| 6 | Zapis | odświeżenie strony – dane zostają |
| 7 | PDF | generowanie oferty, plik pobrany, ponowne pobranie z listy ofert |
| 8 | XLSX | eksport pobrany, nazwa pliku = numer projektu |
| 9 | Ponowne otwarcie | wylogowanie, logowanie, projekt z tymi samymi kwotami i wersją |
| 10 | Uprawnienia | podgląd: brak przycisków edycji, brak przełącznika ujawnienia kosztów |

Kryterium: scenariusze 1–9 zielone w CI przed pilotażem.

## 7. Etap 2 – PostgreSQL 18 (2026-12-05, gałąź `etap-2`)

| Baza | Wynik | Pominięte |
|---|---|---|
| SQLite | 146 passed | 10: testy tylko dla PostgreSQL (9), kosztorysy Karola (1) |
| PostgreSQL 18.7 | 148 passed | 8: moduł kopii SQLite (7), kosztorysy Karola (1) |

Nowe testy: `test_postgres.py` (migracja pustej bazy: 14 JSONB, 15 CHECK, 9 indeksów trigramowych, 0 dat bez
strefy; blokada migracji czeka na zwolnienie; równoległe wersje i projekty mają różne numery),
`test_database_parity.py` (wyszukiwanie z polskimi literami, CHECK, unikalny numer oferty – obie bazy),
`test_pg_transfer.py` (pełna kopia z wersją i ofertą, idempotencja, odmowy, sekwencje, wykrycie zmienionej ceny).
Test mutacyjny: po usunięciu blokad numeracji testy równoległe padają w 3 z 3 przebiegów.
Raport zgodności bazy 0.1.0: `docs/reports/E2-05-baza-0.1.0/migration_report.md` (ZGODNE).

## 8. Etap 3 – firmy i izolacja (2026-12-05, gałąź `etap-3`)

| Wariant | Wynik lokalnie | CI (93cf8eb) |
|---|---|---|
| SQLite | 238 passed, 24 skipped (testy tylko PostgreSQL, kosztorysy Karola) | zielone |
| PostgreSQL 18 (rola właściciela, schemat z modeli) | 251 passed, 11 skipped (moduł kopii SQLite, kosztorysy Karola) | zielone |
| PostgreSQL 18 + RLS (schemat z migracji, rola `wyceny_app` bez BYPASSRLS) | 251 passed, 11 skipped | 252 passed, 11 skipped; `app.db_roles check` OK |

Nowe w 3b: `test_rls.py` (10), `test_isolation_routes.py` (88 przypadków generowanych z OpenAPI, 3 pominięte
z uzasadnieniem: klucz w obrębie własnej firmy, format eksportu). Testy mutacyjne: polityka `USING (true)` →
5 z 10 testów RLS pada; cofnięcie poprawki `client_id` i filtra eksportu → 3 testy izolacji padają; test „sam
RLS bez filtra ORM” uruchomiony bez RLS → pada (pokazuje dane firmy A). Testy złote i referencyjne bez zmian.

## 9. Etap 4a – role, sesje, hasła (2026-12-05, gałąź `etap-4`)

| Wariant | Wynik lokalnie (b7f4f84) |
|---|---|
| SQLite | 633 passed, 25 skipped |
| PostgreSQL 18 | 646 passed, 12 skipped |
| PostgreSQL 18 + RLS (rola `wyceny_app`) | 647 passed, 11 skipped |
| Frontend (Vitest) | 18 passed; lint 0 błędów; build OK |

Nowe: `test_permissions.py` (374 przypadki trasa × rola, lista tras z aplikacji – nowa trasa bez
uprawnienia lub bez wpisu dla employee = błąd), `test_sessions.py` (10), `test_members.py` (5),
`test_passwords.py` (12), `src/roles.test.tsx` (7). Mutacje: usunięcie pola z allowlisty / dodanie pola
kosztowego → test macierzy pada; wylogowanie bez usunięcia sesji → `test_sessions` pada.

Test w przeglądarce (Playwright, dane DEMO, konto Pracownika): przed poprawkami 3 ekrany przestawały się
renderować (edytor projektu, materiały, ustawienia), bo serwer już nie wysyłał pól kosztowych – naprawione
(osobny podgląd projektu). Ten sam przegląd ujawnił, że `/api/assemblies` przepuszczał koszt jednostkowy
sprzętu (trasa była oznaczona „bez kosztów z definicji”) – dodana lista pól i dane testowe ze sprzętem,
test najpierw padł, po poprawce przechodzi. Sprawdzono też: cookie niewidoczne dla skryptu, zapis bez CSRF
= 403, po odebraniu dostępu sesja Pracownika = 401, „Wyloguj wszędzie” wraca do logowania.

## 10. Etap 5a – archiwum ofert (2026-12-05, gałąź `etap-5`)

| Wariant | Wynik lokalnie |
|---|---|
| SQLite (magazyn na dysku) | 644 passed, 26 skipped |
| PostgreSQL 18 (magazyn na dysku) | 655 passed, 15 skipped |
| PostgreSQL 18 + RLS + magazyn S3 (SeaweedFS) | CI 074ccb6 zielone |
| Frontend | 19 passed |

Nowe: `test_documents.py` (10): te same bajty po zmianie danych firmy, logo, stawek, cen, ilości i wariantu
przy „zepsutym” silniku i generatorze PDF; zamrożone opcje (409 przy innych); rozbicie tylko dla ról z kosztami;
uszkodzony/brakujący plik = błąd 500 z komunikatem; awaria magazynu = brak oferty i wersji; oferta sprzed 0.6.0
odtworzona raz i oznaczona; izolacja dokumentów per firma; dysk bez nadpisywania i z kontrolą kluczy; S3 (gdy
dostępny); `app.documents check`. `test_backup.py` (+2): kopia i odtworzenie plików dokumentów.

## 11. Etap 5b – niezmienność i historia (2026-12-06, gałąź `etap-5`)

| Wariant | Wynik lokalnie |
|---|---|
| SQLite | 684 passed, 27 skipped |
| PostgreSQL 18 (schemat z `create_all`) | 695 passed, 16 skipped |
| PostgreSQL 18 + RLS + magazyn S3 (SeaweedFS, schemat z migracji) | 696 passed, 15 skipped |
| Frontend (Vitest) | 23 passed |
| Przeglądarka (Playwright, baza próbna SQLite) | blokada, „Wróć do wyceny”, wersje, historia zestawu i ustawień – bez błędów strony |

Nowe: `test_locking.py` (5) – każda trasa zmieniająca treść zablokowanego projektu = 409, odblokowanie tylko
z powodem, wyzwalacze zatrzymują surowe `UPDATE`/`DELETE` (dokładny komunikat „wyceny:”), wersja robocza
edytowalna; `test_assembly_history.py` (4) – wersje 1–3 zestawu do odczytu, Pracownik 403, inna firma 404,
niezmienność w ORM i w bazie; `test_settings_history.py` (5) – stawka, współczynnik (dodanie/zmiana/usunięcie),
narzuty i warunki firmy z autorem i starą wartością, brak wpisu przy zapisie bez zmiany, izolacja per firma,
niezmienność; `test_immutability.py` (3) – zmiana wszystkich ustawień i „zepsuty” silnik nie zmieniają
wersji, sum ani PDF; powrót do wyceny + przywrócenie wersji odtwarza sumy oferty.

## 12. Etap 6a – infrastruktura (2026-12-06, gałąź `etap-6`)

| Wariant | Wynik |
|---|---|
| SQLite | 695 passed, 27 skipped (lokalnie i CI) |
| PostgreSQL 18 (schemat z `create_all`) | 706 passed, 16 skipped |
| PostgreSQL 18 + RLS + magazyn S3 (SeaweedFS, schemat z migracji) | 707 passed, 15 skipped |
| Frontend (Vitest) | 23 passed (bez zmian w 6a) |
| Wdrożenie end-to-end (`deploy/ci/e2e.sh`, lokalnie i job CI `deploy-e2e`, commit `bf6c363`) | zielone |

Nowe: `test_observability.py` (11) – `/api/ready` 200 i 503 przy niedostępnym magazynie, identyfikator
żądania (tylko bezpieczne znaki), log dostępu bez parametrów zapytania, filtr Sentry (brak e-maili, treści
żądań, SQL, zmiennych lokalnych, okruszków), konfiguracja Sentry z wyłączonym zbieraniem danych, schemat
nowszy niż kod (odmowa / `SCHEMA_ALLOW_NEWER`), kopia plików ofert (bez nadpisywania, weryfikacja SHA-256),
ocena strażnika kopii, formaty logów.

Wdrożenie end-to-end (obrazy zbudowane w CI, compose z Caddy, bazą z WAL-G i magazynem S3):
1. pierwsze wdrożenie i założenie właściciela przez `app.seed --generate-password`;
2. test dymny przez Caddy: logowanie, zmiana hasła, projekt, pozycja, oferta, ponowne pobranie PDF –
   identyczne bajty;
3. PITR: dane przed chwilą T → kopia bazowa → dane po T → „awaria” (usunięcie bazy) → odtworzenie do T
   w ok. **20 s** (lokalnie): oba projekty sprzed T są, SHA-256 oferty zgodny, projektu spod T nie ma;
   `app.documents check` zgłasza tylko pliki ofert wystawionych po T (oczekiwane – pliki są w magazynie,
   rekordów już nie);
4. aktualizacja do nowej wersji obrazu;
5. celowo zepsuty obraz → test gotowości nie przechodzi → automatyczny powrót do poprzedniej wersji,
   aplikacja odpowiada.

Nie testowano w 6a (czeka na 6b): prawdziwy serwer i certyfikat Let's Encrypt (ocena TLS), wysyłka
zdarzenia do prawdziwego Sentry UE, kopie w Hetzner z blokadą obiektów, odtworzenie na nowej maszynie
z pomiarem RTO, alerty.

## 13. Etap 7a – bezpieczeństwo i RODO (2026-12-06, gałąź `etap-7`)

| Wariant | Wynik |
|---|---|
| SQLite | 812 passed, 28 skipped |
| PostgreSQL 18 (schemat z `create_all`) | 823 passed, 17 skipped |
| PostgreSQL 18 + RLS + magazyn S3 (schemat z migracji) | 825 passed, 15 skipped |
| Frontend (Vitest, tsc, oxlint) | 23 passed, bez błędów typów, lint bez błędów |
| Wdrożenie end-to-end z TOTP (`deploy/ci/e2e.sh`) | zielone lokalnie (PITR ~18 s) |
| OWASP ZAP (`deploy/ci/zap.sh`) | zob. niżej |

Nowe testy: `test_mfa.py` (wektory RFC 6238, logowanie dwuetapowe, powtórzony kod, limit prób, kody zapasowe,
wymuszenie dla Owner/Admin, wymóg firmy, reset), `test_security.py` (nagłówki, no-store, `/docs`, limity
zapytań i ciężkich operacji, 413, import – rozmiar, wiersze, bomba ZIP, defusedxml, path traversal, sygnatura logo,
dziennik pobrań/eksportów, nietypowe dane bez 500), `test_gdpr.py` (eksport klienta, anonimizacja i skan
wszystkich tabel firmy na pozostałości danych), `test_tenant_deletion.py` (eksport firmy, wniosek/cofnięcie/
usunięcie na PostgreSQL+RLS+S3 i SQLite, rola aplikacji nie może użyć furtki operatora, usunięcie konta),
`test_retention.py`, nowe przypadki w `test_sessions.py` (`__Host-`, Clear-Site-Data, bezczynność, lista
i kończenie sesji) i `test_passwords.py` (długie hasła, stare skróty, lista popularnych, słowa kontekstowe).

Skan OWASP ZAP – pierwszy przebieg z logowaniem znalazł: **błędy 500** (PostgreSQL odrzucał znak NUL, zbyt długie
teksty i identyfikatory 19 cyfr – nieobsłużony DataError) → poprawione (422, test `test_malformed_input_never_500`);
„path traversal” na `POST /api/suppliers` (niska pewność – nazwa „suppliers” odbita w odpowiedzi JSON, brak dostępu
do plików; wyłączone dla tego adresu w `zap-rules.tsv`; w kolejnych przebiegach ten sam fałszywy alarm na `PUT /api/suppliers/{id}` i `PUT /api/clients/{id}` – ZAP wpisuje w pole nazwy ostatni człon adresu („10”); decyzją Karola (2026-12-06 17:09) reguła 6 wyłączona dla tras CRUD `/api/<zasób>/<id>` (pola tekstowe nie dotykają plików; serwowanie plików sprawdza osobny test i krok w `e2e.sh`)); „XSS trwały w JSON” (niska pewność – API zwraca JSON,
React wyświetla tekst, CSP blokuje skrypty inline; ostrzeżenie zamiast błędu). Drugi przebieg po poprawkach (lokalnie, ok. 18 min): skan bazowy 0 FAIL, skan API 0 błędów poza tym fałszywym alarmem, **0 odpowiedzi 5xx** w logu aplikacji (skrypt od teraz przerywa test przy każdej 5xx). Przegląd ręczny (nie ZAP) znalazł
błąd krytyczny path traversal w serwowaniu frontendu (SECURITY_ASVS.md §1).

## 4. Czego nie testowano

- Uruchomienia nowego `start.bat` na Windows – czeka na test Karola (paczka `wyceny-etap1-aktualizacja.zip`; uwaga: paczka sprzed przeglądu końcowego, nowa paczka po akceptacji zmian).
- Interfejsu w przeglądarce klik po kliku (sprawdzone build, serwowanie i API, z którego UI korzysta). Ręczny przegląd UI planuję w etapie 5 razem z testami E2E.
- PostgreSQL (w tym blokada migracji `pg_advisory_xact_lock`) – etap 2.
- Kosztorysy referencyjne Karola (D-14).
- Obciążenia większego niż 40 równoległych żądań i projektów większych niż demo.

## 5. Regresja

Etap 1: pełny przebieg testów po każdym zadaniu, 8 testów złotych bez zmian co do grosza po każdej zmianie, test migracji na prawdziwej bazie 0.1.0, uruchomienie aplikacji (§6).
