# MIGRATION_PLAN – plan migracji

Stan: §2 **zaimplementowany w etapie 2** (`python -m app.migrate_sqlite_to_pg`, rewizja `e2a1b3c4d5f6`); kopie wykonywane wyłącznie na dev/staging. §3–4 – plan.

> **Decyzja D-07 (b), 2026-12-05:** produkcja SaaS startuje z **pustą bazą**. Obecna baza SQLite (głównie dane testowe) nie jest automatycznie przenoszona do produkcji. Skrypt z §2 służy do przeniesienia **kopii** obecnej bazy na dev/staging (testy porównawcze i zgodności SQLite/PostgreSQL), zawsze po pełnej kopii i weryfikacji (W-4). Krok „firma nr 1 z obecnych danych” z §3 dotyczy tylko środowisk testowych; na produkcji pierwsza firma powstaje przez rejestrację. Obejmuje: (1) kolejność migracji całego systemu, (2) migrację danych SQLite → PostgreSQL, (3) migrację do modelu wielofirmowego. Zasady nadrzędne z master promptu: nie usuwać ani nie nadpisywać danych, każda migracja weryfikowalna i odtwarzalna, oryginalna baza SQLite nie jest usuwana.

## 0. Strategia bazy produkcyjnej (D-07 b) – potwierdzona w przeglądzie etapu 1

- Produkcja startuje z **pustą** bazą PostgreSQL: schemat z `python -m app.migrate`, bez żadnych danych
  z SQLite i bez danych DEMO.
- Obecna baza SQLite pozostaje **archiwum** i bazą testową: służy do testów porównawczych, testów
  aktualizacji (`tests/fixtures/baza-0.1.0-demo.sqlite.gz`) i ćwiczeń odtworzenia. Nie jest
  importowana do produkcji – ani automatycznie, ani ręcznie, a skrypt z §2 odmówi zapisu do bazy
  produkcyjnej (`APP_ENV=production`) oraz do bazy niepustej.
- Pierwsza firma produkcyjna powstaje przez rejestrację/onboarding (etap 3–4), z własnymi danymi;
  nie z danych demo i nie z kopii katalogu startowego oznaczonego `is_demo`.
- Zabezpieczenia już w kodzie (etap 1): konfiguracja produkcyjna odrzuca SQLite; `app.seed`
  w produkcji odmawia `--demo`, adresów `example.com` i stałego hasła; backup/restore SQLite
  nie działa dla PostgreSQL.

## 0a. Proces migracji schematu (od etapu 1)

Migracje schematu są osobnym krokiem wdrożenia (`python -m app.migrate`), aplikacja ich nie
uruchamia. Kolejność kontrolowana (jedna głowa, odmowa dla nieznanej wersji bazy), blokada
równoczesnych migracji (PostgreSQL: advisory lock, SQLite: plik blokady), kopia przed migracją,
zasada expand → contract (wstecznie zgodne przez jedno wydanie). Szczegóły: DEPLOYMENT_GUIDE §1, §3.

## 1. Kolejność migracji

| Krok | Co | Warunek wejścia | Weryfikacja |
|---|---|---|---|
| 0 | Audyt (zrobione) | – | dokumenty |
| 1 | Stabilizacja na SQLite: repozytorium, kopie, migracje jako osobny krok, sekrety, testy złote, CI (**wykonane, czeka na akceptację**) | akceptacja audytu | testy złote = wyniki MVP |
| 2 | Schemat PostgreSQL (bez firm) + skrypt przenoszenia danych + testy na PostgreSQL w CI | krok 1 | liczby rekordów, sumy kontrolne, wyniki silnika identyczne |
| 3 | Model firm: `tenants`, `tenant_members`, `tenant_id` we wszystkich tabelach, RLS, role bazy | krok 2 (RLS istnieje tylko w PostgreSQL) | testy izolacji dwóch firm, wyniki silnika identyczne |
| 4 | Użytkownicy: sesje, zaproszenia, reset hasła, role per firma | krok 3 | testy uprawnień |
| 5 | Niezmienność: zatwierdzanie wersji, archiwum PDF w S3 | kroki 3–4, storage | testy z §11 promptu |
| 6 | Infrastruktura: Docker, staging, produkcja, kopie, monitoring | kroki 2–5 | ćwiczenie odtworzenia |
| 7 | Bezpieczeństwo i RODO | krok 6 | przegląd ASVS, test penetracyjny |
| 8 | Płatności i panel SaaS | krok 7 | testy webhooków |

Uzasadnienie kolejności: PostgreSQL przed firmami, bo RLS i role bazodanowe istnieją tylko w PostgreSQL, a testowanie izolacji na SQLite dałoby fałszywe poczucie bezpieczeństwa. Firmy przed systemem użytkowników, bo zaproszenia i role dotyczą członkostwa w firmie.

## 2. Migracja danych SQLite → PostgreSQL (etap 2)

### 2.1 Przygotowanie schematu
- Ten sam model SQLAlchemy, nowa rewizja Alembic tylko tam, gdzie PostgreSQL wymaga zmian: `JSON` → `JSONB`, `DateTime(timezone=True)` → `timestamptz`, ograniczenia `CHECK` dla ilości i kwot ≥ 0, indeksy `pg_trgm` do wyszukiwania.
- `alembic upgrade head` na pustej bazie PostgreSQL + `alembic check`.

### 2.2 Skrypt `migrate_sqlite_to_pg.py`
1. **Kopia przed migracją:** `python -m app.backup create` (spójna kopia + manifest z SHA-256, liczbami wierszy i sumami projektów – gotowe w etapie 1). Bez zweryfikowanej kopii skrypt odmawia uruchomienia. Cel: wyłącznie dev/staging (D-07 b).
2. **Odczyt:** źródło otwierane **tylko do odczytu** (`file:...?mode=ro`). Oryginał nigdy nie jest modyfikowany ani usuwany.
3. **Kolejność tabel:** wg zależności kluczy obcych (`Base.metadata.sorted_tables`).
4. **Konwersja wartości:** kwoty i ilości odczytywane jako `Decimal` i kwantyzowane do skali kolumny (H-09; każda rozbieżność > 0 po kwantyzacji trafia do raportu), daty naiwne traktowane jako UTC, JSON bez zmian (kwoty w wersjach są tekstem).
5. **Zachowanie identyfikatorów** (wersje JSON odwołują się do id), potem ustawienie sekwencji na `max(id) + 1`.
6. **Idempotencja:** tabela `migration_runs` (id przebiegu, SHA-256 źródła, status). Uruchomienie ponowne:
   - baza docelowa pusta → pełny import;
   - ten sam plik źródłowy już zaimportowany i zweryfikowany → nic nie robi, kończy się sukcesem;
   - baza docelowa zawiera inne dane → skrypt zatrzymuje się bez zmian (nie ma trybu „dopisz”, żeby nie duplikować).
7. **Transakcja:** cały import w jednej transakcji. Błąd = wycofanie, raport z tabelą i wierszem.

### 2.3 Weryfikacja (raport `migration_report.json`)
- liczba rekordów w każdej tabeli: źródło = cel;
- suma kontrolna per tabela: SHA-256 z posortowanych wierszy w postaci kanonicznej (kwoty jako tekst po kwantyzacji);
- **wyniki silnika:** dla każdego projektu i każdej wersji przeliczenie przed (na SQLite) i po (na PostgreSQL): netto, VAT, brutto, koszt, marża, roboczogodziny oraz cena jednostkowa każdej pozycji – zgodność co do grosza;
- losowe 20 ofert: PDF wygenerowany przed i po – identyczna treść tekstowa;
- logowanie użytkowników działa (hashe haseł przeniesione bez zmian).

### 2.4 Odtworzenie / wycofanie
Dotyczy środowisk testowych (D-07 b). SQLite pozostaje źródłem prawdy instalacji lokalnej, dopóki Karol nie zaakceptuje raportu. Wycofanie = dalsza praca na SQLite (nic nie zostało w nim zmienione). Po przełączeniu: kopia PostgreSQL przed każdą kolejną migracją schematu.

## 3. Migracja do modelu wielofirmowego (etap 3)

1. Rewizja Alembic A (rozszerzenie, bez usuwania): tabele `tenants`, `tenant_members`, `invitations`; kolumny `tenant_id` **nullable**.
2. Skrypt danych: utworzenie firmy nr 1 (dane z `company_settings`), członkostwa z obecnych użytkowników (mapowanie ról ADR-007), uzupełnienie `tenant_id` we wszystkich tabelach. Idempotentny (`WHERE tenant_id IS NULL`).
3. Weryfikacja: 0 wierszy z `tenant_id IS NULL`, liczby rekordów bez zmian, wyniki silnika identyczne.
4. Rewizja Alembic B (zawężenie): `tenant_id NOT NULL`, FK, unikalności złożone (`(tenant_id, code)`, `(tenant_id, number)` itd.), indeksy, polityki RLS, `FORCE ROW LEVEL SECURITY`, uprawnienia ról bazy.
5. Testy izolacji (dwie firmy) i uprawnień. Dopiero potem usunięcie `users.role` (osobna rewizja, po potwierdzeniu, że nic z niej nie korzysta).

Każda rewizja: kopia → upgrade na kopii produkcji na stagingu → raport → produkcja. Każda rewizja ma `downgrade` albo udokumentowaną procedurę odtworzenia z kopii, jeśli `downgrade` jest niemożliwy (np. po usunięciu kolumny).

## 4. Migracja plików (etap 5)
- Logo z `company_settings.logo` do S3 (`tenants/{id}/branding/logo.*`), kolumna w bazie zostaje do czasu weryfikacji.
- Istniejące oferty: brak oryginalnych PDF. Oznaczenie `pdf_origin = 'regenerated'` i wygenerowanie PDF z zamrożonej wersji z adnotacją w metadanych. Nowe oferty: `pdf_origin = 'original'`.

## 4a. Warunki wejścia do etapu 2 (wynik przeglądu etapu 1)

- Akceptacja etapu 1 przez Karola i scalenie `etap-1` → `main` (po jego teście `start.bat`).
- Granice wartości (`app/limits.py`) odpowiadają typom NUMERIC – dane przyjęte przez API dadzą się
  zapisać w PostgreSQL.
- Daty zawsze UTC (`UTCDateTime`) – zgodne z `timestamptz`.
- Testy złote i referencyjne gotowe do porównania wyników SQLite vs PostgreSQL.
- Blokada migracji dla PostgreSQL (advisory lock) jest w `migrations/env.py`, ale **nie była jeszcze
  uruchomiona na PostgreSQL** – pierwszy test w CI etapu 2.

## 5. Ryzyka migracji

| Ryzyko | Zabezpieczenie |
|---|---|
| zmiana historycznych kwot | porównanie wyników silnika co do grosza dla każdego projektu i wersji |
| utrata danych | kopia + źródło tylko do odczytu + jedna transakcja |
| duplikaty przy ponownym uruchomieniu | `migration_runs` + odmowa importu do niepustej bazy |
| błędne przypisanie do firmy | jedna firma przy migracji, testy izolacji przed dodaniem drugiej |
| różnice SQLite/PostgreSQL w zachowaniu aplikacji | testy CI na obu bazach od etapu 2 |
| długi czas przestoju | dane MVP są małe, migracja potrwa sekundy–minuty; mimo to próba na stagingu z pomiarem czasu |
