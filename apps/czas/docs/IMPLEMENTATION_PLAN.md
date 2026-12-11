# IMPLEMENTATION_PLAN – plan MVP, etapy, ryzyka i zależności

Wersja: 0.1 (etap 1) · 2026-12-05

## 1. Cel MVP

**Właściciel w każdym tygodniu wie, kto ile pracował, nad czym, ile to kosztowało (w PLN) i kto jest nieobecny – a pracownik wpisuje tydzień w 2 minuty z telefonu.**

Kryterium biznesowe każdego modułu (zasada priorytetu ze specyfikacji):

| Moduł | Uzasadnienie biznesowe | W MVP |
|---|---|---|
| Pracownicy + warunki z historią | podstawa wszystkich obliczeń | **tak** |
| Karty tygodniowe + zatwierdzanie | główny proces dzienny | **tak** |
| Czas projektowy | koszt projektów | **tak** |
| Miesięczna ewidencja (UOP podstawowy, zadaniowy, zlecenie/B2B – ewidencja godzin) | obowiązek pracodawcy | **tak** |
| Urlopy (wypoczynkowy, na żądanie, okolicznościowy, opieka, bezpłatny, choroba, dni wolne umowne) | planowanie obsady, obowiązek ewidencji | **tak** |
| Wielowalutowość + NBP + koszty pracy | wymóg specyfikacji (obowiązkowe w v1) | **tak** |
| Projekty (lista, członkowie, budżet h, koszt plan/rzecz.) | kontrola kosztów | **tak** |
| Zadania – lista + „moje zadania” | organizacja pracy | **tak, uproszczone** |
| Zadania – Kanban, kalendarz, załączniki | wygoda | po MVP (etap 6b) |
| Dashboard administratora | szybki przegląd | **tak** (liczniki z linkami) |
| Raporty XLSX/CSV, ewidencja PDF | kadry, księgowość | **tak** (zestaw podstawowy) |
| Delegacje i wydatki | kontrola kosztów podróży | po MVP (etap 8) |
| System równoważny, grafiki zmianowe, dyżury | tylko jeśli firma ich używa | po MVP, na żądanie |
| Powiadomienia e-mail | przypomnienia | w aplikacji: MVP; e-mail: gdy będzie domena |
| Dokumenty pracownika (pliki w profilu) | wygoda | po MVP |

## 2. Etapy (zgodne z §16 specyfikacji)

Rozmiar: S ≈ do 3 dni roboczych, M ≈ 1–2 tygodnie, L ≈ 2–4 tygodnie pracy jednej osoby z asystentem AI. Szacunki orientacyjne.

### ETAP 1 – Audyt i architektura ✅ (ten dokument)
Wynik: 6 dokumentów + analiza. **Bramka**: akceptacja Karola i decyzje D-01…D-10 (§4).

### ETAP 2 – Fundament (M)
- Nowe repozytorium, struktura modułów, Dockerfile, compose (app, worker, db, minio, mailpit), CI (ruff, pytest na PostgreSQL, `alembic check`, oxlint, Vitest, build, pip-audit, npm audit).
- Przeniesienie z wycen: `config`, sesje/CSRF, hasła, limit logowania, `permissions` (nowe role), `audit_log`, `migrate`, eksporty bezpieczne, klient `api.ts`.
- Tabele: `companies`, `company_settings`, `users`, sesje, `audit_log`, `files`, `currencies`, `public_holidays` (generator świąt).
- Polecenie `python -m app.setup` (firma + OWNER z losowym hasłem i wymuszoną zmianą).
- Szkielet frontendu: layout mobile-first, logowanie, zmiana hasła, użytkownicy.
- **Kryterium**: OWNER loguje się, zakłada konta z rolami; test macierzowy trasa × rola działa; CI zielone.

### ETAP 3 – Kartoteki i warunki zatrudnienia (M)
- `teams`, `positions`, `work_schedules`, `employees`, `employment_terms`, `pay_terms` (z EXCLUDE), zakres zespołu (`employee_scope`).
- Ekrany: lista pracowników, profil, oś czasu zmian, formularz „nowe warunki od dnia”.
- Import pracowników z XLSX (jednorazowo, z walidacją) – jeśli Karol ma dane w Excelu (D-09).
- **Kryterium**: zmiana stawki/waluty od daty nie zmienia historii; manager widzi tylko zespół; pola płacowe niewidoczne bez `pay.view` (test).

### ETAP 4 – Karty czasu i zatwierdzanie (L) – najważniejszy
- `worktime/rules.py` (czyste funkcje) + przypadki referencyjne T-01…T-12.
- Karty, dni, przydziały projektowe (wymaga minimalnego modułu projektów – lista projektów i członkowie wchodzą tutaj), statusy, rewizje, blokady okresów, przypomnienia.
- Panel pracownika (telefon): tydzień, wypełnianie wg harmonogramu, kopiowanie, autozapis, historia.
- Panel przełożonego: do zatwierdzenia, odrzucenie z powodem, korekta z powodem, zatwierdzanie zbiorcze.
- Miesięczna ewidencja (UOP podstawowy/zadaniowy, niepełny etat, ewidencja godzin UZ/B2B) + PDF/XLSX.
- **Kryterium**: test użyteczności – pracownik uzupełnia tydzień na telefonie w < 2 min; ewidencja zgodna z przypadkami potwierdzonymi przez kadry.

### ETAP 5 – Urlopy i nieobecności (M)
- Słownik rodzajów, naliczanie (`leave/accrual.py` + przypadki referencyjne), wnioski, akceptacja, salda, kalendarz, powiązanie z kartami i ewidencją, wpisy L4 przez kadry.
- **Kryterium**: saldo zgodne z obliczeniem kadr dla wszystkich obecnych pracowników na dzień startu.

### ETAP 6 – Projekty, zadania, harmonogramy (M)
- 6a (MVP): projekty pełne (budżet h, status, członkowie, czas rzeczywisty), zadania – lista, moje zadania, komentarze, historia.
- 6b (po MVP): Kanban, kalendarz, załączniki.

### ETAP 7 – Wielowalutowość i koszty (M)
- `currencies`, `exchange_rates`, klient NBP + zadania workera + backfill, polityka kursu, `labor_costs` (provisional/frozen), zamrażanie przy blokadzie.
- Raporty kosztów: pracownik, zespół, projekt, miesiąc, wg walut, w PLN, nadgodziny, szacowany koszt pracodawcy.
- Przypadki referencyjne C-01…C-07.
- **Kryterium**: przykład ze specyfikacji (A: 100 h × 22 EUR, B: 160 h × 100 PLN) daje raport z kursem, datą, tabelą i źródłem; nowy kurs nie zmienia zamrożonego miesiąca.

> **Uwaga do kolejności**: rekomenduję zrobić etap 7 **przed** etapem 6 (zaraz po urlopach albo równolegle z etapem 5). Koszt pracy w PLN to sedno „kontroli kosztów”, a pełne zadania mogą poczekać. Model danych walut powstaje już w etapie 3 (`pay_terms`), więc kolejność jest technicznie dowolna.

### ETAP 8 – Delegacje, raporty i eksport (M)
- Delegacje i wydatki (wielowalutowe, załączniki paragonów, zatwierdzanie, stawki diet jako dane).
- Komplet raportów §15 specyfikacji w XLSX/CSV/PDF, dashboard rozszerzony.

### ETAP 9 – Testy, bezpieczeństwo, wdrożenie (M)
- Testy E2E (Playwright) głównych ścieżek, przegląd bezpieczeństwa, nagłówki, limity.
- Serwer produkcyjny, TLS, kopie zapasowe + **próba odtworzenia**, monitoring (healthcheck, błędy), procedura aktualizacji.
- Szkolenie: krótka instrukcja dla pracownika (1 strona) i przełożonego.
- Pilotaż z 2–3 osobami przez 2 tygodnie przed uruchomieniem dla całej firmy.

### Definicja MVP (pierwsze uruchomienie produkcyjne)
Etapy 2, 3, 4, 5, 7, 6a + podstawowe raporty i wdrożenie z etapu 9. Szacunkowo **ok. 3–4 miesiące** pracy jednej osoby z asystentem AI (przy zachowaniu tempa i standardów z wycen).

## 3. Testy – strategia

| Poziom | Co | Narzędzie |
|---|---|---|
| Reguły (czyste funkcje) | czas pracy, ewidencja, saldo urlopu, koszty, kursy | pytest, przypadki referencyjne (jak „złote” w wycenach) |
| API | każda trasa, macierz trasa × rola × zakres, pola płacowe | pytest + TestClient + PostgreSQL |
| Migracje | upgrade → check → downgrade → upgrade | CI |
| Frontend | komponenty karty czasu, obliczenia podglądu | Vitest + Testing Library |
| E2E | wpis tygodnia → zatwierdzenie → blokada → ewidencja → koszt | Playwright (etap 9) |

## 4. Decyzje do podjęcia przez Karola przed etapem 2

| Nr | Pytanie | Rekomendacja |
|---|---|---|
| D-01 | Akceptacja stacku z wycen (ADR-01) | tak |
| D-02 | `company_id` od początku, bez RLS (ADR-02) | tak |
| D-03 | Tylko PostgreSQL, bez SQLite (ADR-03) | tak |
| D-04 | Hosting i domena | **Decyzja Karola (2026-12-06): na później.** Rozwój i testy lokalnie w Dockerze; serwer potrzebny najpóźniej do testów na telefonach (etap 4) |
| D-05 | Koszt godziny dla wynagrodzenia miesięcznego | **Decyzja Karola: stawkę godzinową kosztu ustawia pracodawca** (pole `cost_hourly_rate` w warunkach wynagrodzenia); gdy nie ustawiona – podpowiedź kwota / wymiar |
| D-06 | Kto widzi stawki | **Decyzja Karola: tylko szef (OWNER).** Kierownik, administrator i księgowa widzą godziny, nie stawki ani kwoty kosztów |
| D-07 | Wymóg pełnego podziału godzin na projekty przy wysyłce karty | tak, dla osób przypisanych do projektów |
| D-08 | Formy umów i systemy czasu pracy | **Decyzja Karola: umowy o pracę i umowy zlecenie.** MVP obsługuje tylko te dwie formy (B2B i dzieło zostają w modelu danych na przyszłość, bez ekranów i reguł). System czasu: podstawowy + niepełny etat; inne – do potwierdzenia |
| D-09 | Skąd dane startowe (Excel, inny program) i ilu jest pracowników / jakie formy umów | import z XLSX w etapie 3 |
| D-10 | Kto potwierdza zasady ewidencji i urlopów | **Decyzja Karola: szef, kierownik i administrator** – przegląd przypadków T-xx i naliczania urlopów przed etapem 4 |
| D-11 | Kolejność: koszty (etap 7) przed pełnymi zadaniami (etap 6) | tak |
| D-12 | Nazwa repozytorium i aplikacji | do wyboru (robocza: `kadry-czas`) |

## 5. Zagrożenia

| Nr | Ryzyko | Wpływ | Działanie |
|---|---|---|---|
| R-01 | Błędna interpretacja przepisów o czasie pracy (doba pracownicza, nadgodziny z przeciętnej, praca w niedziele/święta) | ewidencja niezgodna z prawem | przypadki referencyjne zatwierdzone przez kadry przed implementacją; reguły wersjonowane; system ostrzega, nie „naprawia” danych |
| R-02 | Rozrost zakresu (Kanban, delegacje, równoważny, offline) przed uruchomieniem podstaw | opóźnienie MVP | twarda definicja MVP (§2); każdy dodatek z uzasadnieniem biznesowym |
| R-03 | Konwencja przerw (wliczana 15 min vs niewliczana) | różnice w godzinach | ustalić z kadrami (D-10); oznaczenie `paid` w przerwach |
| R-04 | Pracownicy nie uzupełniają kart regularnie | brak danych do kosztów | ergonomia mobilna, „wypełnij wg harmonogramu”, przypomnienia, licznik „nieuzupełnione karty” na dashboardzie |
| R-05 | Niedostępność API NBP | brak przeliczeń | zadania z ponowieniami, pobieranie na żądanie, kurs ręczny, blokada zamrożenia bez kursu |
| R-06 | Dane osobowe pracowników (RODO) | ryzyko prawne | minimalizacja (bez PESEL, rachunku), hosting w UE, dziennik dostępu do danych płacowych, umowa powierzenia z dostawcą hostingu, polityka retencji |
| R-07 | Saldo urlopów startowych niezgodne z dotychczasową ewidencją | spory z pracownikami | import sald z potwierdzeniem kadr, korekta z powodem |
| R-08 | Brak domeny i dostawcy e-mail (hosting odłożony – D-04) (ten sam problem blokuje etap 4b w wycenach) | brak resetu hasła i przypomnień e-mail | MVP działa z powiadomieniami w aplikacji i resetem hasła przez administratora; e-mail po D-04 |
| R-09 | Równoległa praca nad wycenami i nowym systemem | rozproszenie | etapy nowego systemu startują po zamknięciu bieżącego etapu wycen lub w ustalonych blokach |
| R-10 | Zmiany przepisów (np. staż pracy od 2026, nowe święta jak 24.12) | błędne salda / wymiary | parametry jako dane (`leave_types`, `public_holidays`), reguły z wersją |

## 6. Zależności

| Zależność | Dla | Kiedy potrzebna |
|---|---|---|
| Decyzje D-01…D-12 | całość | przed etapem 2 |
| Nowe repozytorium GitHub (prywatne) | etap 2 | start etapu 2 – mogę je utworzyć po akceptacji |
| Serwer (VPS) i domena | testy na telefonach, pilotaż, e-mail | najpóźniej w trakcie etapu 4 (testy użyteczności na telefonach) |
| Osoba z kadr / biura rachunkowego | weryfikacja ewidencji i urlopów | przed etapem 4 i 5 |
| Lista pracowników, umów, harmonogramów, sald urlopów | import, testy na prawdziwych przypadkach | etap 3 / 5 |
| S3-compatible storage | zdjęcia, załączniki, PDF | MinIO w dev od etapu 2; produkcyjny dostawca w etapie 9 |
| API NBP | kursy | etap 7 (publiczne, bez klucza) |
| Moduły wspólne z wycen | etap 2 | kopiowanie z `main` wycen (v0.5.0) |
