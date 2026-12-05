# PROJECT_TASKS – rejestr zadań

Statusy: `TODO` · `IN_PROGRESS` · `TESTING` · `BLOCKED` · `DONE`.
Zasada: `DONE` tylko po implementacji **i** rzeczywiście wykonanych testach, z wpisem, jak testowano. Dokument jest aktualizowany po każdym zadaniu. Opisy, nakłady i kryteria – PRODUCT_ROADMAP.md (wersja 2, etapy 0–8). Stan etapów – IMPLEMENTATION_STATUS.md.

Ostatnia aktualizacja: 2026-12-05 14:30 (po decyzjach Karola D-01…D-14, przed rozpoczęciem etapu 1).

## Etap 0 – Audyt techniczny

| ID | Zadanie | Status | Jak testowano / uwagi |
|---|---|---|---|
| E0-01 | Audyt MVP i rejestr problemów (MASTER_AUDIT) | DONE | 34/34 testy, migracje, build, 15 testów celowanych na żywej instancji |
| E0-02 | Audyt pod SaaS i dokumenty z master promptu (PROJECT_AUDIT, CURRENT/TARGET_ARCHITECTURE, MIGRATION_PLAN, SECURITY_PLAN, TECHNICAL_DECISIONS, IMPLEMENTATION_STATUS) | DONE | dodatkowo: `typeof()` kwot w SQLite, `pip-audit`, `npm audit`, `npm outdated` |
| E0-03 | Decyzje D-01…D-14 | DONE | odpowiedzi Karola 2026-12-05 14:22, wpisane w TECHNICAL_DECISIONS §2–3; D-10, D-12 odłożone, D-11 czeka na księgowego |
| E0-04 | Zgoda na rozpoczęcie etapu 1 | BLOCKED | czeka na Karola (W-5) |

## Etap 1 – Stabilizacja MVP

| ID | Zadanie | Problem | Status | Uwagi |
|---|---|---|---|---|
| E1-02 | Repozytorium Git z kodem 0.1.0 | – | BLOCKED | wymaga podłączenia GitHuba (D-13) |
| E1-03 | Kopia i odtworzenie SQLite | C-02 | TODO | |
| E1-04 | Kopia + migracje przy każdym starcie | C-03 | TODO | |
| E1-05 | Sekrety poza skryptami i repo, wymuszenie zmiany hasła | H-04 | TODO | |
| E1-06 | Koszty w ofercie tylko dla edytora | H-02 | TODO | |
| E1-07 | Rynek DE/EUR wyłączony flagą, dashboard tylko PLN | H-03, W-1 | TODO | D-02 a: bez usuwania kodu i danych |
| E1-08 | Daty z offsetem UTC | M-05 | TODO | |
| E1-09 | CI | H-06 | BLOCKED | zależy od E1-02 |
| E1-10 | Testy złote silnika | zasada 4 | TODO | demo od razu; 10–15 kosztorysów od Karola (D-14) dołączane po otrzymaniu; kopia obecnej bazy po pełnej kopii i weryfikacji (W-4) |
| E1-11 | Moduł konfiguracji z walidacją, `.env.example` | H-04, L-08 | TODO | |
| E1-12 | Ujednolicona walidacja zakresów | M-04, H-07 | TODO | |
| E1-13 | Neutralizacja formuł w XLSX/CSV | M-06 | TODO | |
| E1-14 | Ostrzeżenia o brakach cen sprzętu i robocizny | M-02 | TODO | |
| E1-15 | Porządki w duplikatach, GET bez zapisu | L-05, M-16 | TODO | |
| E1-16 | Vitest + pierwsze testy frontendu, React Router 7 | H-06, M-20 | TODO | |

## Etap 2 – SQLite → PostgreSQL

| ID | Zadanie | Status |
|---|---|---|
| E2-01 | Rewizja Alembic dla PostgreSQL | TODO |
| E2-02 | Testy na PostgreSQL w CI | TODO |
| E2-03 | Skrypt migracji danych (idempotentny, z kopią) | TODO |
| E2-04 | Raport weryfikacji | TODO |
| E2-05 | Kopia obecnej bazy na dev/staging + raport zgodności (nie produkcja, D-07 b) | TODO |

## Etap 3 – Multi-tenancy

| ID | Zadanie | Status |
|---|---|---|
| E3-01 | Tabele firm i `tenant_id` (nullable) | TODO |
| E3-02 | Firma nr 1 i uzupełnienie `tenant_id` | TODO |
| E3-03 | Kontekst firmy w żądaniu i repozytoriach | TODO |
| E3-04 | NOT NULL, unikalności złożone, RLS, role bazy | TODO |
| E3-05 | Ustawienia i biblioteka startowa per firma, `catalog_ref` pod synchronizację (D-06 a, W-2) | TODO |
| E3-06 | Generowane testy izolacji | TODO |
| E3-07 | Dokumentacja modelu firm i autoryzacji | TODO |

## Etap 4 – System użytkowników

| ID | Zadanie | Status |
|---|---|---|
| E4-01 | Sesje serwerowe + CSRF | TODO |
| E4-02 | Rejestracja i zakładanie firmy | BLOCKED (D-10) |
| E4-03 | Reset hasła, limity prób | BLOCKED (D-10) |
| E4-04 | Zaproszenia | BLOCKED (D-10) |
| E4-05 | Role Owner/Admin/Estimator/Employee (Employee bez kosztów i marż, D-03 a) | TODO |
| E4-06 | Zmiana firmy, członkowie, odbieranie uprawnień | TODO |
| E4-07 | UI kont i firm | TODO |

## Etap 5 – Historia i niezmienność

| ID | Zadanie | Status |
|---|---|---|
| E5-01 | Storage S3 i moduł dokumentów | TODO |
| E5-02 | Archiwalna oferta PDF | TODO |
| E5-03 | Zatwierdzanie wersji, blokada po wysłaniu | TODO |
| E5-04 | Historia składu zestawów | TODO |
| E5-05 | Testy niezmienności (§11 promptu) | TODO |
| E5-06 | VAT per pozycja (8/23), konfigurowalne ceny stałe wobec narzutów | BLOCKED (D-11 – księgowy) |
| E5-07 | Historia stawek, współczynników, narzutów i VAT (W-3) | TODO |

## Etap 6 – Infrastruktura

| ID | Zadanie | Status |
|---|---|---|
| E6-01 | Docker i konfiguracje środowisk | TODO |
| E6-02 | Hosting UE (jeden VPS, D-01), HTTPS | TODO |
| E6-03 | PostgreSQL z PITR/WAL, RPO ≤ 15 min, RTO ≤ 4 h, testy odtwarzania (D-08) | TODO |
| E6-04 | Logi, health, Sentry UE z konfiguracją prywatności (D-09) | TODO |
| E6-05 | CI/CD ze stagingiem | TODO |
| E6-06 | Procedury aktualizacji i odtwarzania | TODO |

## Etap 7 – Bezpieczeństwo i RODO

| ID | Zadanie | Status |
|---|---|---|
| E7-01 | Przegląd ASVS L2 | TODO |
| E7-02 | Rate limiting, limity rozmiaru, upload | TODO |
| E7-03 | Nagłówki, `/docs` na produkcji | TODO |
| E7-04 | Funkcje RODO | TODO |
| E7-05 | Procedura incydentów, rejestr przetwarzania | TODO |
| E7-06 | DAST i test penetracyjny | TODO |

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
