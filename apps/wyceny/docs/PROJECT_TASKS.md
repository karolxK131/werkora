# PROJECT_TASKS – rejestr zadań

Statusy: `TODO` · `IN_PROGRESS` · `TESTING` · `BLOCKED` · `DONE`.
Zasada: `DONE` tylko po implementacji **i** rzeczywiście wykonanych testach, z wpisem, jak testowano. Dokument jest aktualizowany po każdym zadaniu. Opisy, nakłady i kryteria – PRODUCT_ROADMAP.md (wersja 2, etapy 0–8). Stan etapów – IMPLEMENTATION_STATUS.md.

Ostatnia aktualizacja: 2026-12-05 16:30 (przegląd końcowy etapu 1, czeka na test start.bat i akceptację Karola).

## Etap 0 – Audyt techniczny

| ID | Zadanie | Status | Jak testowano / uwagi |
|---|---|---|---|
| E0-01 | Audyt MVP i rejestr problemów (MASTER_AUDIT) | DONE | 34/34 testy, migracje, build, 15 testów celowanych na żywej instancji |
| E0-02 | Audyt pod SaaS i dokumenty z master promptu (PROJECT_AUDIT, CURRENT/TARGET_ARCHITECTURE, MIGRATION_PLAN, SECURITY_PLAN, TECHNICAL_DECISIONS, IMPLEMENTATION_STATUS) | DONE | dodatkowo: `typeof()` kwot w SQLite, `pip-audit`, `npm audit`, `npm outdated` |
| E0-03 | Decyzje D-01…D-14 | DONE | odpowiedzi Karola 2026-12-05 14:22, wpisane w TECHNICAL_DECISIONS §2–3; D-10, D-12 odłożone, D-11 czeka na księgowego |
| E0-04 | Zgoda na rozpoczęcie etapu 1 | DONE | Karol 2026-12-05: repozytorium + CI, potem etap 1 |

## Etap 1 – Stabilizacja MVP

| ID | Zadanie | Problem | Status | Uwagi |
|---|---|---|---|---|
| E1-02 | Repozytorium Git z kodem 0.1.0 | – | DONE | prywatne `karolxK131/wyceny`, `main` = 0.1.0 + dokumenty; etap 1 na gałęzi `etap-1`; `start.bat` dodany dopiero po usunięciu sekretów |
| E1-03 | Kopia i odtworzenie SQLite | C-02 | DONE | `app/backup.py` (create/list/verify/restore, manifest SHA-256 + liczby wierszy + sumy projektów). `test_backup.py`: kopia → zniszczenie danych → odtworzenie = identyczny stan; uszkodzona kopia i brak manifestu odrzucone; rotacja tylko kopii automatycznych |
| E1-04 | Kopia + migracje przy każdym starcie | C-03 | DONE | nowy `start.bat`: kopia (przy błędzie stop) → `alembic upgrade head` przy każdym starcie. `test_upgrade.py`: baza utworzona kodem 0.1.0 → kopia → migracje → `alembic check`, dane i sumy bez zmian, przeliczenie silnikiem = zapisane sumy, odtworzenie kopii = stan 0.1.0. Ręcznie: serwer na zaktualizowanej bazie 0.1.0 (logowanie, dashboard, SPA) |
| E1-05 | Sekrety poza skryptami i repo, wymuszenie zmiany hasła | H-04 | DONE | `backend/.env` z losowym kluczem (`app/setup_local.py`), losowe hasło startowe, `users.must_change_password` (migracja `c7a1a15554f6`), 403 dla innych operacji do czasu zmiany; logowanie hasłem `Admin12345` wymusza zmianę. `test_passwords.py`, `test_setup_local.py`, `test_config.py`, testy frontendu |
| E1-06 | Koszty w ofercie tylko dla edytora | H-02 | DONE | `reveal_breakdown` dla roli podglądu → 403. `test_roles.py` |
| E1-07 | Rynek DE/EUR wyłączony flagą, dashboard tylko PLN | H-03, W-1 | DONE | `ENABLED_MARKETS=PL`, `app/markets.py`, `/api/app-config`; nowe projekty/stawki/dostawcy/ceny/oferty DE → 422, dane DE zostają i można je otworzyć; dashboard tylko PLN + liczba pominiętych. `test_markets.py`; testy DE działają po włączeniu flagi |
| E1-08 | Daty z offsetem UTC | M-05 | DONE | typ `UTCDateTime`; API zwraca `+00:00`. `test_timestamps.py` |
| E1-09 | CI | H-06 | DONE | GitHub Actions: pytest, migracje + `alembic check`, pip-audit, Vitest, oxlint, build, npm audit (blokujący). Wszystkie przebiegi na `etap-1` zielone |
| E1-10 | Testy złote silnika – przypadki demo | zasada 4 | DONE | 8 przypadków wygenerowanych na wersji 0.1.0 (narzuty 3 układów, rabat, ceny stałe, ryczałt, poziomy i warunki, ekipa, sprzęt/transport/braki). Każda zmiana etapu 1 sprawdzona: wynik co do grosza bez zmian |
| E1-10b | Testy złote – kosztorysy Karola i kopia obecnej bazy | zasada 4, W-4 | BLOCKED | czeka na 10–15 **rzeczywistych** kosztorysów (D-14) i plik bazy z komputera Karola; syntetyczne S02–S13 (R-10) tego nie zastępują; generator `tests/golden/generate.py` gotowy |
| E1-11 | Moduł konfiguracji z walidacją, `.env.example` | H-04, L-08 | DONE | `app/config.py`, produkcja wymaga `SECRET_KEY` i PostgreSQL, znane klucze odrzucane. `test_config.py` |
| E1-12 | Ujednolicona walidacja zakresów | M-04, H-07 | DONE | `app/limits.py` (granice z typów NUMERIC), współczynniki 0–10, narzut −100…1000%, wyrażenia ilości z limitem długości/zakresu. `test_validation.py` |
| E1-13 | Neutralizacja formuł w XLSX/CSV | M-06 | DONE | XLSX: tekst zawsze jako tekst; CSV: apostrof, import go usuwa. `test_export_safety.py` |
| E1-14 | Ostrzeżenia o brakach cen sprzętu i robocizny | M-02 | DONE | ostrzeżenie silnika dla sprzętu bez ceny; oferta z brakami cen wymaga potwierdzenia. `test_missing_prices.py`, testy złote bez zmian |
| E1-15 | Porządki w duplikatach, GET bez zapisu | L-05, M-16 | DONE | GET bez INSERT/UPDATE/DELETE (sprawdzane nasłuchem SQL), „Nowy z projektu” = ustawienia jak „Duplikuj”. `test_cleanup.py` |
| E1-16 | Vitest + pierwsze testy frontendu, React Router 7 | H-06, M-20 | DONE | react-router-dom 7.18.7, `npm audit` 0 podatności, testy Vitest w CI (7) |

### Przegląd końcowy etapu 1 (polecenie Karola 2026-12-05 16:04)

| ID | Zadanie | Status | Jak testowano / uwagi |
|---|---|---|---|
| R-01 | Migracje jako osobny krok (`app.migrate`), kontrola kolejności, blokada równoczesnych migracji, aplikacja tylko sprawdza schemat | DONE | `test_migrate.py` (8), symulacja `start.bat`; blokada PostgreSQL w `env.py` – test na PostgreSQL w etapie 2 |
| R-02 | Pierwsze uruchomienie: hasło poza logiem, plik usuwany po zmianie, unieważnianie sesji (`token_version`, migracja `c87f11fb4c82`) | DONE | `test_passwords.py`, Vitest (nowy token po zmianie) |
| R-03 | Rzeczywiste ćwiczenie kopii i odtworzenia + wymagania PITR (D-08) | DONE | `docs/audit/backup_restore_drill.py`: wszystkie kroki OK; BACKUP_AND_RECOVERY.md §3 |
| R-04 | Struktura i szablon kosztorysów referencyjnych | DONE | `tests/reference`, szablon XLSX, konwersja, przykład syntetyczny oznaczony; kosztorysy Karola – E1-10b |
| R-05 | Specyfikacja bezpieczeństwa roli Employee | DONE (specyfikacja) | EMPLOYEE_ROLE_SECURITY_SPEC.md, inwentaryzacja 36 tras GET; wdrożenie – etap 4 |
| R-06 | Weryfikacja parsera `.env` | DONE | utwardzony (export, komentarze w linii, cudzysłowy, błędy z numerem linii); 9 nowych testów; zostaje własny parser (bez nowej zależności) |
| R-07 | Test przepływu E2E (API) + plan E2E w przeglądarce | DONE (API) | `test_e2e_flow.py`; plan Playwright – TESTING_REPORT §6.4, wdrożenie etap 4–5 |
| R-08 | GitHub: prywatność, `.gitignore`, sekrety w historii, CI, ochrona `main`, rollback | DONE (weryfikacja) | repo prywatne, brak sekretów i plików `.env`/`.db`; ochrona `main` wymaga GitHub Pro – rekomendacja w DEPLOYMENT_GUIDE §4 |
| R-10 | 12 syntetycznych kosztorysów referencyjnych S02–S13 (fikcyjne ceny, na prośbę Karola) | DONE | rachunek kontrolny niezależny od silnika (`tests/reference/synthetic_cases.py`), 12/12 zgodne co do grosza, test mutacyjny zaokrągleń wykrywa różnice; RAPORT_SYNTETYCZNY.md. **Nie zamyka E1-10b** (brak danych rzeczywistych) |
| R-09 | D-07 b: produkcja z pustą bazą, blokady danych demo | DONE | `test_production_db.py`; MIGRATION_PLAN §0 |

### Warunki akceptacji etapu 1

| Warunek | Status |
|---|---|
| Test nowego `start.bat` na komputerze Karola (aktualizacja istniejącej bazy, logowanie, zmiana hasła, projekty) | czeka na Karola – po przeglądzie potrzebna nowa paczka |
| Decyzja Karola o włączeniu ochrony `main` (GitHub Pro) albo akceptacja procesu bez niej | czeka na Karola |
| Kosztorysy referencyjne (E1-10b) | **nie blokuje** etapu 1 (rekomendacja: wymagane przed etapem 2, bo migracja PostgreSQL potrzebuje testu porównawczego na prawdziwych danych) |

## Etap 2 – SQLite → PostgreSQL

| ID | Zadanie | Status |
|---|---|---|
| E2-00 | PostgreSQL 18 dla programisty (`docker-compose.dev.yml`) i w CI | TESTING – czeka na akceptację etapu |
| E2-01 | Rewizja Alembic `e2a1b3c4d5f6`: JSONB, 15 CHECK, unikalny numer oferty, pg_trgm; blokady numeracji | TESTING – `test_postgres.py`, `test_database_parity.py`, upgrade/check/downgrade w CI na obu bazach |
| E2-02 | Cały zestaw testów na SQLite i PostgreSQL 18 w CI | TESTING – CI zielone (macierz) |
| E2-03 | Skrypt `app.migrate_sqlite_to_pg` (idempotentny, z kopią, tylko dev/staging) | TESTING – `test_pg_transfer.py` (5) |
| E2-04 | Raport weryfikacji (`migration_report.json` + `.md`) | TESTING – wykrywa celowo zmienioną cenę |
| E2-05 | Kopia bazy na dev/staging + raport zgodności (nie produkcja, D-07 b) | CZĘŚCIOWO – baza 0.1.0: ZGODNE (`docs/reports/E2-05-baza-0.1.0`); baza Karola – czeka na plik |

## Etap 3 – Multi-tenancy

| ID | Zadanie | Status |
|---|---|---|
| E3-01 | Tabele firm, `tenant_id` (NOT NULL), unikalności per firma – rewizja `e3a1f0c2b7d9` | DONE – migracja na danych i pustej bazie, downgrade z danymi, obie bazy |
| E3-02 | Firma nr 1 i uzupełnienie `tenant_id` (w migracji; pusta baza bez firmy) | DONE – baza 0.1.0, test PostgreSQL z rolami, wyniki silnika bez zmian |
| E3-03 | Kontekst firmy: filtr w każdym zapytaniu (`app/tenancy.py`), firma w tokenie, przełączanie | DONE – `test_tenancy.py`; firma w `set_config('app.tenant_id', …, true)` (3b) – `test_rls.py` |
| E3-04 | RLS + FORCE (rewizja `f3b4c5d6e7a8`), rola `wyceny_app` bez BYPASSRLS (`app.db_roles`), kontrola przy starcie (NOT NULL i unikalności przeniesione do 3a) | DONE – `test_rls.py` (10, test mutacyjny polityki), CI `backend (postgres-rls)` |
| E3-05 | Ustawienia i biblioteka startowa per firma, `catalog_ref` (D-06 a, W-2) | DONE – nowa firma bez cen i bez przykładów, `python -m app.tenants` |
| E3-06 | Generowane testy izolacji (z OpenAPI: wszystkie trasy, odwołania w treści, listy i eksporty, suma kontrolna) | DONE – `test_isolation_routes.py` (88 przypadków); znalezione i naprawione przecieki – raport etapu 3 |
| E3-07 | Dokumentacja modelu firm i autoryzacji | DONE – `TENANCY_AND_AUTH.md` (przegląd przy akceptacji) |

## Etap 4 – System użytkowników

| ID | Zadanie | Status |
|---|---|---|
| E4-01 | Sesje serwerowe + CSRF | DONE – cookie HttpOnly + CSRF, `user_sessions`, wyloguj / wyloguj wszędzie |
| E4-02 | Rejestracja i zakładanie firmy | BLOCKED (4b: dostawca e-maili U-1 + domena) |
| E4-03a | Limit prób logowania, polityka haseł (min. 12, lista popularnych) | DONE |
| E4-03 | Reset hasła e-mailem | BLOCKED (4b: dostawca e-maili U-1 + domena) |
| E4-04 | Zaproszenia | BLOCKED (4b: dostawca e-maili U-1 + domena) |
| E4-05 | Role Owner/Admin/Estimator/Employee (Employee bez kosztów i marż, D-03 a) | DONE – `app/permissions.py`, `test_permissions.py` (374) |
| E4-06 | Zmiana firmy, członkowie, odbieranie uprawnień | DONE – odebranie dostępu, przekazanie firmy, `python -m app.passwords` |
| E4-07a | UI: sesja w cookie, członkowie firmy, podgląd Pracownika, wyloguj wszędzie | DONE – Vitest 18, test w przeglądarce |
| E4-07b | UI rejestracji, zaproszeń, resetu + E2E | BLOCKED (4b) |
| E4-08 | Moduł e-mail (EmailLabs, Mailpit w dev) | BLOCKED (4b: domena + SPF/DKIM/DMARC) |

## Etap 5 – Historia i niezmienność

| ID | Zadanie | Status |
|---|---|---|
| E5-01 | Storage S3 i moduł dokumentów | DONE – dysk/S3, `documents` z RLS, `app.documents check`, kopia obejmuje pliki |
| E5-02 | Archiwalna oferta PDF | DONE – te same bajty po zmianach, zamrożone opcje i warianty, oferty sprzed 0.6.0 oznaczone |
| E5-03 | Zatwierdzanie wersji, blokada po wysłaniu | DONE – status wersji, blokada w statusach po wysłaniu (409), „Wróć do wyceny” z powodem, wyzwalacze w bazie |
| E5-04 | Historia składu zestawów | DONE – `assembly_versions` (RLS, niezmienna), widok historii |
| E5-05 | Testy niezmienności (§11 promptu) | DONE – zmiana wszystkich ustawień i „zepsuty” silnik: wersja, sumy i PDF bez zmian (SQLite, PG, PG+RLS) |
| E5-06 | VAT per pozycja (8/23), konfigurowalne ceny stałe wobec narzutów | BLOCKED (D-11 – księgowy) |
| E5-07 | Historia stawek, współczynników, narzutów i VAT (W-3) | DONE – `settings_changes` (kto, kiedy, było/jest); VAT globalny, bez edycji w aplikacji |
| E5-08 | UI: zatwierdzenie, blokada, dokumenty oferty, historia zestawów i ustawień | DONE – Vitest + test w przeglądarce |

## Etap 6 – Infrastruktura

| ID | Zadanie | Status |
|---|---|---|
| E6-01 | Docker i konfiguracje środowisk | DONE (0.8.0) |
| E6-02 | Hosting UE (jeden VPS, D-01), HTTPS | TODO |
| E6-03 | PostgreSQL z PITR/WAL, RPO ≤ 15 min, RTO ≤ 4 h, testy odtwarzania (D-08) | IN_PROGRESS (E6-03a DONE; E6-03b – ćwiczenie na serwerze w 6b) |
| E6-04 | Logi, health, Sentry UE z konfiguracją prywatności (D-09) | IN_PROGRESS (E6-04a DONE; E6-04b alerty i Sentry UE w 6b) |
| E6-05 | CI/CD ze stagingiem | IN_PROGRESS (E6-05a DONE; E6-05b staging w 6b) |
| E6-06 | Procedury aktualizacji i odtwarzania | TODO |

## Etap 7 – Bezpieczeństwo i RODO

| ID | Zadanie | Status |
|---|---|---|
| E7-01 | Przegląd ASVS L2 | DONE – 7a: SECURITY_ASVS.md (253 wymagania), poprawki z testami (path traversal – krytyczny, hasła > 72 B, cookie __Host-, bezczynność, sesje, defusedxml); otwarte częściowe opisane |
| E7-02 | Rate limiting, limity rozmiaru, upload | DONE – 7a (test_security.py) |
| E7-03 | Nagłówki, `/docs` na produkcji | DONE – 7a (test_security.py, skan ZAP) |
| E7-04 | Funkcje RODO | DONE – 7a: dziennik (a), klient (b), firma (c), konto (d), retencja (e); test_gdpr, test_tenant_deletion, test_retention |
| E7-05 | Procedura incydentów, rejestr przetwarzania | TESTING – projekty w docs/legal/ do przeglądu prawnika; E7-05b (regulamin, polityka, akceptacja umowy) w 7b |
| E7-06 | DAST i test penetracyjny | 7a: ZAP w CI (E7-06a) TESTING; 7b: staging + TLS (E7-06b), zewnętrzny pentest (E7-06c) TODO |
| E7-07 | MFA (TOTP) dla wymaganych ról (ASVS 5.0 L2, 6.3.3) | DONE – 7a (test_mfa.py, test wdrożenia z TOTP) |

## Etap 8 – Płatności i administracja SaaS

| ID | Zadanie | Status |
|---|---|---|
| E8-01 | Porównanie operatorów płatności | TODO |
| E8-02 | Plany i subskrypcje | BLOCKED (D-12) |
| E8-03 | Webhooki | BLOCKED (D-12) |
| E8-04 | Limity planów, zawieszanie | TODO |
| E8-05 | Panel operatora | TODO |
| E8-06 | Rozdzielenie fakturowania | TODO |

## Zadania z wersji 1 planu przeniesione poza etapy 1–8

Raporty per piętro/pomieszczenie, edytor tekstów oferty, import wsadowy (M-19), wiek cen (M-17), zawody jako FK (L-09), kontrola konfliktów edycji (M-07), przenoszenie pozycji (M-03), przywracanie usuniętej pozycji (M-08), kalkulatory (M-13), drobne LOW – do rozpisania przed pilotażem (etap 9). §13b UStG i rynek DE – po decyzji D-02.

## Dziennik zmian statusów

| Data | Zadanie | Zmiana | Dowód |
|---|---|---|---|
| 2026-12-05 | E0-01 | → DONE | MASTER_AUDIT.md, TESTING_REPORT.md |
| 2026-12-05 | E0-02 | → DONE | PROJECT_AUDIT.md i dokumenty z master promptu |
| 2026-12-05 | — | plan przebudowany wg etapów 0–8 (roadmapa v2) | PRODUCT_ROADMAP.md |
| 2026-12-05 | E0-03 | → DONE; E2-05, E3-05, E4-05, E6-02/03/04 odblokowane; dodano E5-07 | decyzje Karola |
| 2026-12-05 | etap 1 | zaakceptowany, scalony do `main` (0.2.0, PR #1) | decyzja Karola |
| 2026-12-05 | E2-00…E2-04 | → TESTING (DONE po akceptacji etapu 2) | CI, raport etapu 2 |
| 2026-12-05 | E2-05 | → częściowo (baza 0.1.0); baza Karola czeka na plik | raport E2-05 |
| 2026-12-05 | etap 2 | zaakceptowany, scalony do `main` (0.3.0, PR #2) | decyzja Karola |
| 2026-12-05 | E3-01/02/03/05 | → TESTING (część 3a); NOT NULL i unikalności per firma przeniesione z E3-04 do 3a | raport 3a |
| 2026-12-05 | 3a | zaakceptowana przez Karola, start 3b | decyzja Karola |
| 2026-12-05 | E3-04, E3-06, E3-07 | → TESTING (DONE po akceptacji etapu 3) | CI 3 warianty, raport etapu 3 |
| 2026-12-05 | etap 3 | zaakceptowany, scalony do `main` (0.4.0, PR #3); E3-01…E3-07 → DONE | decyzja Karola |
| 2026-12-05 | etap 4 | plan zaakceptowany z rekomendacjami U-1…U-6; start 4a | decyzja Karola |
| 2026-12-05 | E4-01, E4-03a, E4-05, E4-06, E4-07a | → TESTING (DONE po akceptacji etapu 4) | CI 3 warianty, raport cząstkowy 4a |
| 2026-12-05 | etap 4a | zaakceptowana, scalona do `main` (0.5.0); E4-01, E4-03a, E4-05, E4-06, E4-07a → DONE | decyzja Karola |
| 2026-12-05 | etap 4b | odłożony (wrócimy po domenie i DNS); E4-02/03/04/07b/08 BLOCKED | decyzja Karola |
| 2026-12-05 | etap 5 | plan STAGE_5_PLAN.md do akceptacji; dodano E5-08 | — |
| 2026-12-05 | etap 5 | plan zaakceptowany z H-1…H-6; start 5a | decyzja Karola |
| 2026-12-05 | E5-01, E5-02 | → TESTING (5a) | CI, raport cząstkowy 5a |
| 2026-12-05 | etap 5a | zaakceptowana, scalona do `main` (0.6.0); E5-01, E5-02 → DONE; start 5b | decyzja Karola |
| 2026-12-06 | E5-03, E5-04, E5-05, E5-07, E5-08 | → TESTING (5b); raport etapu 5 do akceptacji | testy SQLite/PG/PG+RLS+S3, CI |
| 2026-12-06 | etap 5b | zaakceptowana (z blokadą we wszystkich statusach po wysłaniu), scalona do `main` (0.7.0); E5-03/04/05/07/08 → DONE | decyzja Karola |
| 2026-12-06 | etap 6 | plan STAGE_6_PLAN.md do akceptacji (I-1…I-6, podział 6a/6b) | polecenie Karola |
| 2026-12-06 | etap 6 | plan zaakceptowany z I-1…I-6; start 6a | decyzja Karola |
| 2026-12-06 | E6-01, E6-03a, E6-04a, E6-05a | → TESTING (6a); raport cząstkowy 6a | testy SQLite/PG/PG+RLS+S3, e2e wdrożenia, CI |
| 2026-12-06 | etap 6a | zaakceptowana, scalona do `main` (0.8.0); E6-01, E6-03a, E6-04a, E6-05a → DONE | decyzja Karola |
| 2026-12-06 | etap 6b | odłożony do czasu kont i domeny | decyzja Karola |
| 2026-12-06 | etap 7 | plan STAGE_7_PLAN.md do akceptacji (J-1…J-7, podział 7a/7b); dodano E7-07 | decyzja Karola |
| 2026-12-06 | etap 7 | plan zaakceptowany z J-1…J-7; start 7a | decyzja Karola |
| 2026-12-06 | E7-01, E7-02, E7-03, E7-04, E7-05, E7-06a, E7-07 | → TESTING (7a); raport cząstkowy 7a; błąd krytyczny path traversal (od 0.1.0) poprawiony | testy SQLite/PG/PG+RLS+S3, e2e wdrożenia z TOTP, ZAP, CI |
| 2026-12-06 | etap 7a | zaakceptowana, scalona do `main` (0.9.0); E7-01/02/03/04/05(projekty)/06a/07 → DONE w zakresie 7a | decyzja Karola |
