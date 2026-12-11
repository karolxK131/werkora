# Plan etapu 2 – SQLite → PostgreSQL

Stan: **plan zaakceptowany 2026-12-05 (PostgreSQL 18, P-1); etap wykonany, raport w IMPLEMENTATION_STATUS.md.**
Gałąź robocza: `etap-2` (od `main` = 0.2.0). Szczegóły techniczne: MIGRATION_PLAN.md §2.

## 1. Cel

Aplikacja działa na PostgreSQL tak samo jak na SQLite: te same wyniki co do grosza, wszystkie testy
zielone na obu bazach, schemat tworzony wyłącznie przez `python -m app.migrate`. To warunek etapu 3
(firmy i RLS istnieją tylko w PostgreSQL).

## 2. Zakres i poza zakresem

| W etapie 2 | Poza etapem 2 |
|---|---|
| Rewizja schematu pod PostgreSQL (JSONB, timestamptz, CHECK ≥ 0, indeksy wyszukiwania) | firmy, `tenant_id`, RLS (etap 3) |
| Testy całego zestawu na PostgreSQL w CI (obok SQLite) | serwer produkcyjny, VPS, kopie PITR (etap 6) |
| PostgreSQL lokalnie dla programisty w Dockerze (`docker compose`) | zmiana instalacji Karola na Windows – **zostaje na SQLite** |
| Skrypt kopiowania SQLite → PostgreSQL **tylko dla dev/staging** (D-07 b) | import danych do produkcji (zakazany, D-07 b) |
| Raport weryfikacji: liczby rekordów, sumy kontrolne, wyniki silnika, PDF | zmiany algorytmów kalkulacji, M-01 |
| Poprawki zachowań, które na PostgreSQL działają inaczej niż na SQLite | nowe funkcje |

## 3. Zadania (kolejność)

| ID | Zadanie | Kryterium ukończenia | Test |
|---|---|---|---|
| E2-00 | Środowisko: `docker-compose.dev.yml` z PostgreSQL, usługa PostgreSQL w CI, sterownik `psycopg` | `app.migrate` tworzy pusty schemat na PostgreSQL | CI |
| E2-01 | Rewizja Alembic dla PostgreSQL: `JSON`→`JSONB`, `timestamptz`, `CHECK` dla ilości i kwot ≥ 0, unikalności numeracji (wersje projektu, oferty), indeksy `pg_trgm` dla wyszukiwania (`ILIKE`) | `upgrade` + `alembic check` + `downgrade` na pustej bazie PostgreSQL; na SQLite bez zmian zachowania | CI na obu bazach |
| E2-02 | Cały zestaw testów na PostgreSQL w CI (macierz: SQLite + PostgreSQL); pierwszy test blokady migracji (advisory lock) na prawdziwym PostgreSQL | wszystkie testy zielone na obu bazach, testy złote i referencyjne co do grosza | CI |
| E2-03 | Skrypt `migrate_sqlite_to_pg`: zweryfikowana kopia przed startem, źródło tylko do odczytu, kwantyzacja kwot do skali kolumny (H-09), zachowanie id + sekwencje, jedna transakcja, `migration_runs`, odmowa dla bazy niepustej i dla `APP_ENV=production` | idempotentny; nie dopisuje do niepustej bazy; nie zmienia pliku źródłowego (SHA-256 przed = po) | testy skryptu na kopii bazy 0.1.0 (fixture) |
| E2-04 | Raport weryfikacji (`migration_report.json` + czytelny `.md`): liczby rekordów, sumy kontrolne tabel, przeliczenie silnikiem każdego projektu i wersji przed/po, tekst PDF próbki ofert, logowanie | 100% zgodności; każda różnica po kwantyzacji wypisana | raport z fixture 0.1.0 w CI |
| E2-05 | Kopia Twojej bazy na środowisko testowe (nie produkcja) + raport zgodności | raport zgodności zaakceptowany przez Ciebie | ręcznie, na kopii pliku |
| E2-06 | Dokumentacja: DEPLOYMENT_GUIDE (PostgreSQL dla programisty), MIGRATION_PLAN, TESTING_REPORT, IMPLEMENTATION_STATUS, CHANGELOG | dokumenty zgodne z kodem | przegląd |

Nakład (z roadmapy): 5,5–8,5 osobodnia.

## 4. Co już wiadomo z przeglądu kodu (do sprawdzenia testami na PostgreSQL)

- `JSON` w 10 kolumnach (narzuty, stawki VAT, warunki, atrybuty) → `JSONB`; kwoty w JSON wersji są tekstem, więc bez strat.
- Numer wersji projektu (`max + 1`) i numer oferty (`count + 1`) liczone bez blokady: przy dwóch
  równoczesnych zapisach na PostgreSQL mogą się powtórzyć. Rozwiązanie w E2-01: ograniczenie unikalności
  + ponowienie, test równoległego zapisu.
- `ILIKE` działa na obu bazach; na PostgreSQL rozróżnia polskie znaki inaczej niż `LIKE` w SQLite –
  test wyszukiwania z „ł/ó/ż” na obu bazach.
- SQLite przechowuje NUMERIC jako liczbę zmiennoprzecinkową (H-09): skrypt kwantyzuje i raportuje każdą różnicę.
- Kopia/odtworzenie z etapu 1 działa tylko dla SQLite; dla PostgreSQL w etapie 2 wystarcza `pg_dump`
  przed migracją na dev; PITR i automatyczne testy odtworzenia – etap 6 (BACKUP_AND_RECOVERY).

## 5. Decyzje / dane od Ciebie

| Nr | Pytanie | Rekomendacja |
|---|---|---|
| P-1 | Wersja PostgreSQL | **18** – dojrzała (ponad rok poprawek), wspierana przez dostawców hostingu w UE. Wersja 19 wyszła 19.11.2026; CI może ją dodatkowo testować, przejście później bez zmian w kodzie. |
| P-2 | Instalacja na Twoim komputerze | zostaje na SQLite do etapu 6 (serwer). PostgreSQL tylko w CI i u programisty. |
| P-3 | Kopia Twojej bazy do E2-05 | prześlij plik `backend\wyceny.db` (najlepiej kopię z `backend\backups\`) w wątku. Bez niego E2-05 zrobię tylko na bazie testowej 0.1.0 i oznaczę jako częściowe. Plik nie trafi do repozytorium. |

## 6. Kryteria akceptacji etapu 2

1. Wszystkie testy zielone na SQLite i PostgreSQL w CI.
2. Testy złote (8) i referencyjne (13) identyczne co do grosza na obu bazach.
3. Raport migracji bazy 0.1.0 (i Twojej kopii, jeśli prześlesz): 100% rekordów, sumy kontrolne, wyniki silnika i tekst PDF zgodne.
4. Skrypt odmawia: produkcji, bazy niepustej, braku zweryfikowanej kopii; plik źródłowy niezmieniony.
5. Instalacja Windows (SQLite) działa jak w 0.2.0 – test aktualizacji bazy 0.1.0 → 0.2.x zielony.
6. Raport etapu (7 punktów) i Twoja akceptacja przed scaleniem `etap-2` → `main` i przed etapem 3.

## 7. Ryzyka

| Ryzyko | Zabezpieczenie |
|---|---|
| inne zachowanie aplikacji na PostgreSQL | macierz testów na obu bazach od pierwszego commita etapu |
| zmiana historycznych kwot | przeliczenie silnikiem każdego projektu i wersji przed/po |
| utrata danych | zweryfikowana kopia, źródło tylko do odczytu, jedna transakcja |
| przypadkowy import do produkcji | odmowa przy `APP_ENV=production` i bazie niepustej (D-07 b) |
| regresja instalacji Windows | test aktualizacji 0.1.0 w CI, SQLite nadal w macierzy |

## 8. Wycofanie

Etap nie zmienia instalacji Karola (SQLite). Wycofanie kodu: `git revert` scalenia `etap-2`. Bazy
PostgreSQL w etapie 2 są wyłącznie testowe – można je usunąć i odtworzyć skryptem z kopii SQLite.
