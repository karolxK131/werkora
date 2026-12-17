# CHANGELOG

Format: [Keep a Changelog](https://keepachangelog.com/pl/1.1.0/). Wersjonowanie: SemVer.

## [Niewydane]

### Przywracanie wersji (2026-12-17)
- Po „Przywróć wersję” sekcje i pozycje, które nadal są w projekcie, zachowują swoje ID – edycja w drugiej otwartej karcie działa dalej, a sekcja z Projektowania pamięta swój plan (ponowne „Do Wycen” dalej ją zastępuje). Pozycje usunięte od tamtej wersji wracają jako nowe (D19 z testu 15.12).
- Kopia „przed przywróceniem” nie powstaje, gdy bieżący stan jest identyczny z ostatnią wersją (koniec zdublowanych wersji).

### Nowy wygląd „Grafit z bursztynem” (2026-12-06)
- Paleta: jeden akcent bursztynowy (przyciski #B45309 – #D97706 z białym tekstem ma tylko 3,2:1, poniżej WCAG AA), tło #FAFAF9, tekst #1F2937, nagłówki #374151; czerwony/zielony/żółty tylko dla statusów. Tekst przygaszony przyciemniony do 4,6:1.
- Tryb ciemny (grafitowy) jako opcja przełącznikiem w nagłówku; domyślnie tryb jasny.
- Czcionka Inter dołączona do aplikacji (działa bez internetu), cyfry o stałej szerokości w tabelach.
- Zwijany pasek boczny (zapamiętywany): Panel, Projekty, Oferty, Klienci, Biblioteka (materiały, zestawy, robocizna, dostawcy, szablony), Ustawienia.
- Nowa strona **Oferty** – archiwum ofert wszystkich projektów firmy z pobieraniem PDF.
- Edytor wyceny: przyklejony pasek z tytułem projektu i jednym głównym przyciskiem „Wystaw ofertę” (wersja, duplikat, wariant, kosz w „Więcej”); przyklejone nagłówki tabel pozycji; podświetlenie wiersza zamiast pasków; sumy netto/VAT/brutto zawsze widoczne (panel z prawej, na węższych ekranach pasek na dole).
- Formularze (nowa wycena, klienci, dostawcy, nowa czynność) w jednej kolumnie, rzadziej używane pola pod „Więcej”.
- Bez zmian w API, obliczeniach i PDF.

## [0.9.0] – 2026-12-06 (etap 7a zaakceptowany przez Karola)

### Etap 7a – bezpieczeństwo i RODO (2026-12-06, gałąź `etap-7`)

#### Bezpieczeństwo – poprawione błędy
- **Krytyczny (od 0.1.0):** serwowanie frontendu wydawało dowolny plik serwera przez ścieżkę z zakodowanym `../` (`/..%2f..%2fetc/passwd`; w kontenerze także zmienne środowiskowe z kluczami). Dotyczyło też instalacji lokalnej Windows. Poprawione, test regresji, sprawdzenie w teście wdrożenia.
- Hasła dłuższe niż 72 bajty kończyły się błędem 500 (bcrypt 5) – nowe skróty bcrypt(SHA-256), całe hasło do 256 znaków; dotychczasowe skróty działają.
- Import XLSX bez ochrony przed atakami XML (openpyxl bez defusedxml) – dodany `defusedxml`.
- Logo przyjmowane po nagłówku typu – teraz sprawdzana sygnatura PNG/JPG.
- Nietypowe dane (znak NUL, tekst dłuższy niż kolumna, identyfikator poza zakresem bazy) dawały 500 na PostgreSQL – teraz 422; górne granice liczb w kalkulatorach i limitach list (znalezione skanem ZAP).
- Rekord usunięty przez równoległe żądanie między odczytem a zapisem dawał 500 – teraz 409 (także zakleszczenia PostgreSQL); znalezione skanem ZAP w CI.

#### Dodano
- Logowanie dwuskładnikowe TOTP (aplikacja w telefonie) z 10 kodami zapasowymi; **obowiązkowe dla Właściciela i Administratora** (konto bez MFA po zalogowaniu musi je skonfigurować), firma może wymagać od wszystkich; reset przez Właściciela lub `python -m app.passwords mfa-reset`.
- Historia logowań (IP, przeglądarka) i lista aktywnych sesji z kończeniem wybranej po podaniu hasła; wylogowanie po 120 min bezczynności (`SESSION_IDLE_MINUTES`).
- Nagłówki bezpieczeństwa w aplikacji (CSP bez skryptów inline, frame-ancestors, Permissions-Policy, COOP/CORP, nosniff, Referrer-Policy), `Cache-Control: no-store` dla API, `Clear-Site-Data` przy wylogowaniu, cookie `__Host-` w produkcji.
- Limity zapytań (600/min użytkownik, 120/min bez logowania, 20/min operacje ciężkie), limit rozmiaru żądania 25 MB, import ≤ 10 MB i ≤ 20 000 wierszy, XLSX sprawdzany przed rozpakowaniem.
- RODO dla firm: eksport danych klienta (ZIP: JSON + oferty PDF), anonimizacja klienta (kartoteka, projekty, wersje robocze, dziennik; wystawione oferty zostają do końca okresu przechowywania), pełny eksport firmy, wniosek o usunięcie firmy z 30-dniową karencją i usunięcie poleceniem operatora (`python -m app.tenants purge-due`), usunięcie własnego konta.
- Retencja codziennie w kontenerze ops (`python -m app.retention`): sesje 30 dni, próby logowania 1 dzień, dziennik 24 miesiące, oferty zanonimizowanych klientów po okresie przechowywania (domyślnie 6 lat, ustawienie firmy).
- Dziennik zdarzeń: IP i przeglądarka, nieudane logowania, MFA, pobrania ofert, eksporty XLSX/CSV.
- Lista ponad 10 000 popularnych haseł (było 54) i słowa kontekstowe.
- CI: skan OWASP ZAP (bazowy + API z logowaniem TOTP) w jobie `deploy-e2e`; test wdrożenia konfiguruje MFA jak użytkownik.
- Dokumenty: `docs/SECURITY_ASVS.md` (253 wymagania ASVS 5.0 L1–L2), `docs/legal/` (projekty dla prawnika: rejestr art. 30 ust. 2, podprzetwarzający, umowa powierzenia, procedura incydentu 72 h, środki art. 32).

#### Zmieniono
- `/docs`, `/redoc`, `/openapi.json` wyłączone w produkcji.
- Kody zapasowe MFA przechowywane jako bcrypt.
- Migracja `a7b1c2d3e4f5` (kolumny MFA, usuwania, anonimizacji, IP w dzienniku, tabela kodów zapasowych; funkcja niezmienności z kontrolowanym wyjątkiem dla operatora).

## [0.8.0] – 2026-12-06 (etap 6a zaakceptowany przez Karola)

### Etap 6a – infrastruktura bez kont dostawców (2026-12-06, gałąź `etap-6`)

#### Dodano
- Obraz Docker aplikacji (frontend zbudowany w obrazie, użytkownik bez root, healthcheck) i obraz PostgreSQL 18 z WAL-G 3.0.10 (suma kontrolna sprawdzana przy budowie).
- `deploy/compose.prod.yml`: Caddy z HTTPS i nagłówkami bezpieczeństwa, aplikacja, baza z archiwizacją WAL, kopie bazowe, strażnik kopii, zadania migracji i odtworzenia; każda usługa dostaje tylko potrzebne zmienne (aplikacja nie zna hasła właściciela schematu).
- PITR: archiwizacja WAL (`archive_timeout` 60 s), dzienna kopia pełna z retencją, szyfrowanie kopii, skrypt odtworzenia do punktu w czasie (tylko do pustego katalogu danych).
- `deploy/deploy.sh`: kopia przed migracją, migracja, nowa wersja, test dymny, automatyczne wycofanie.
- `/api/ready` (baza, schemat, magazyn), logi JSON z identyfikatorem żądania (bez parametrów zapytań), Sentry włączane `SENTRY_DSN` z usuwaniem danych osobowych.
- Strażnik kopii `python -m app.ops` (opóźnienie WAL, wiek kopii pełnej, sygnał „żyję”) i kopia plików ofert do drugiego magazynu `python -m app.documents mirror` (bez nadpisywania, z weryfikacją SHA-256).
- CI: job `deploy-e2e` (wdrożenie, test dymny, odtworzenie do punktu w czasie, aktualizacja, wycofanie zepsutego obrazu) i publikacja obrazów w GHCR z `main`.

#### Zmieniono
- Zależności testowe przeniesione do `backend/requirements-dev.txt`.
- Baza w wersji nowszej niż kod: odmowa startu jak dotąd, chyba że `SCHEMA_ALLOW_NEWER=1` (tylko przy wycofaniu wdrożenia).

## [0.7.0] – 2026-12-06 (etap 5 zaakceptowany przez Karola)

### Etap 5b – niezmienność i historia (2026-12-06, gałąź `etap-5`)

#### Dodano
- Zatwierdzanie wersji (robocza/zatwierdzona); oferta zatwierdza swoją wersję (rewizja `d7f4a5b6c8e9`, wersje z ofertami oznaczone przy migracji).
- Blokada projektu po wysłaniu oferty (statusy: wysłany, oczekuje, zaakceptowany, w realizacji, zakończony) – zmiana treści = 409; „Wróć do wyceny” z powodem w historii (`POST /api/projects/{id}/reopen`).
- Zatwierdzona wersja, dokument z archiwum, wersja zestawu i historia ustawień są niezmienne także w bazie (wyzwalacze SQLite i PostgreSQL).
- Historia składu zestawów (`assembly_versions`, rewizja `e8a5b6c7d9f0`; `GET /api/assemblies/{id}/versions[/{nr}]`).
- Historia zmian stawek robocizny, współczynników trudności i ustawień firmy (`settings_changes`, rewizja `f9b6c7d8e0a1`; `GET /api/settings/history`).
- Interfejs: baner blokady i okno „Wróć do wyceny”, znacznik i przycisk zatwierdzania wersji, historia zestawu, zakładka „Historia zmian”.
- Testy niezmienności: zmiana wszystkich ustawień i „zepsuty” silnik nie zmieniają wersji, sum ani pobranego PDF.

#### Zmieniono
- Projekty z wysłaną ofertą po aktualizacji są tylko do odczytu, dopóki nie zostaną przywrócone do wyceny.

## [0.6.0] – 2026-12-05 (etap 5a zaakceptowany przez Karola)

### Etap 5a – archiwum ofert (2026-12-05, gałąź `etap-5`)

#### Dodano
- Magazyn dokumentów: dysk lokalny (`DOCUMENTS_DIR`) albo magazyn zgodny z S3 (`STORAGE_BACKEND=s3`, `S3_*`); tabela `documents` z RLS (rewizja `c6e3f4a5b7d8`).
- Oferta zapisywana w archiwum przy wystawieniu (SHA-256 na liście ofert); wersja z rozbiciem kosztów jako osobny dokument tylko dla ról z dostępem do kosztów.
- Kopia `app.backup` obejmuje pliki dokumentów; `python -m app.documents check`.

#### Naprawiono
- Ponowne pobranie oferty generowało PDF od nowa z bieżącymi danymi firmy i logo (H-01) i z **bieżącymi cenami wariantów**, a gubiło opcje wybrane przy wystawieniu – teraz zwracany jest zapisany oryginał, bajt w bajt.

#### Zmieniono
- Oferty wystawione przed 0.6.0 nie mają oryginału: przy pierwszym pobraniu są odtwarzane z zapisanej wersji jeden raz i oznaczane na każdej stronie („nie jest oryginałem wysłanym klientowi”).
- Nowa zależność `boto3` (używana tylko przy magazynie S3).

## [0.5.0] – 2026-12-05 (etap 4a zaakceptowany przez Karola)

### Etap 4a – role, sesje, hasła (2026-12-05, gałąź `etap-4`)

#### Dodano
- Uprawnienia ról w jednym miejscu (`app/permissions.py`); rola Pracownik (employee): domyślna odmowa tras spoza listy i lista dozwolonych pól w odpowiedziach – bez cen zakupu, kosztów, stawek, narzutów, marż.
- Sesje po stronie serwera w cookie `HttpOnly` z ochroną CSRF (rewizja `a4c1d2e3f4b5`); wylogowanie na serwerze, „Wyloguj wszędzie”; zmiana hasła, zmiana roli i odebranie dostępu kończą sesje.
- Limit prób logowania 5/min na konto i 20/min na adres IP (rewizja `b5d2e3f4a6c7`); hasła min. 12 znaków, bez popularnych.
- Członkowie firmy: odebranie dostępu, przekazanie firmy (`POST /api/tenant/transfer-owner`), ochrona właściciela; polecenie operatora `python -m app.passwords`.
- Interfejs: role w firmie na liście użytkowników, podgląd projektu dla Pracownika, ukryte kolumny kosztów i marży.
- Testy: macierz trasa × rola (374), sesje, członkowie, hasła; 7 testów interfejsu.

#### Zmieniono
- Token logowania nie jest już przechowywany w `localStorage`; po aktualizacji każdy musi zalogować się ponownie.
- Rola „Podgląd” = Pracownik bez kosztów; kto potrzebuje kosztów, potrzebuje roli Kosztorysant.
- Duplikat nazwy (naruszenie unikalności) zwraca 409 zamiast 500.

#### Naprawiono (bezpieczeństwo)
- Koszt jednostkowy sprzętu w zestawach był widoczny dla roli podglądu (`/api/assemblies`).
- Eksport JSON nie zawiera tabel sesji i prób logowania.

## [0.4.0] – 2026-12-05 (etap 3 zaakceptowany przez Karola)

### Etap 3b – izolacja firm w bazie (2026-12-05, gałąź `etap-3`)

#### Dodano
- PostgreSQL Row-Level Security + FORCE na wszystkich tabelach firm i dzienniku (rewizja `f3b4c5d6e7a8`); aktywna firma w `set_config('app.tenant_id', …, true)` dla każdej transakcji.
- Osobny adres roli właściciela schematu `MIGRATION_DATABASE_URL`; `python -m app.db_roles provision|check` dla roli aplikacji `wyceny_app` (bez SUPERUSER/BYPASSRLS, tylko DML).
- Kontrola przy starcie (`RLS_CHECK`, w produkcji zawsze `strict`): odmowa startu na roli omijającej RLS lub przy tabeli bez RLS.
- Generowane testy izolacji wszystkich tras API i eksportów; CI z wariantem PostgreSQL + RLS pod rolą aplikacji.
- Dokument `TENANCY_AND_AUTH.md`.

#### Naprawiono (bezpieczeństwo)
- Eksport JSON (`/api/admin/backup`) zwracał dane wszystkich firm i listę wszystkich kont – teraz tylko aktywna firma, jej członkowie, bez skrótów haseł (format `wyceny-backup-2`).
- Odwołania do obiektów innej firmy w treści żądań były zapisywane bez sprawdzenia (klient projektu, kategoria materiału, kategoria nadrzędna, osoba odpowiedzialna) – teraz 404.
- Historia projektu i użycie zestawu dla obiektu innej firmy zwracały pustą listę (200) – teraz 404; identyfikatory spoza projektu w zmianie kolejności sekcji, kopiowaniu pozycji i aktualizacji cen – 404 zamiast cichego pominięcia.
- Zapytania Core o tabele firm (omijające filtr firmy) są blokowane.

### Etap 3a – firmy (2026-12-05, gałąź `etap-3`)

#### Dodano
- Wiele firm w jednej instalacji: `tenants`, `tenant_members` (role owner/admin/estimator/employee), `tenant_id` we wszystkich danych, unikalności per firma (rewizja `e3a1f0c2b7d9`, z firmą nr 1 z istniejących danych).
- Filtr firmy w każdym zapytaniu (`app/tenancy.py`), aktywna firma w tokenie, `POST /api/session/tenant`, wybór firmy w nagłówku.
- Biblioteka startowa nowej firmy bez cen; przykłady DEMO tylko na życzenie; `python -m app.tenants`.

#### Zmieniono
- Lista i edycja użytkowników dotyczy członków aktywnej firmy; logo firmy wymaga zalogowania.

## [0.3.0] – 2026-12-05 (etap 2 zaakceptowany przez Karola)

### Etap 2 – PostgreSQL 18 (2026-12-05, gałąź `etap-2`)

#### Dodano
- Rewizja `e2a1b3c4d5f6`: JSONB, ograniczenia CHECK (≥ 0, VAT 0–100) i indeksy pg_trgm w PostgreSQL; unikalny numer oferty na obu bazach; migracja zatrzymuje się, jeśli dane naruszają nowe ograniczenia.
- `python -m app.migrate_sqlite_to_pg` – kopia SQLite → PostgreSQL tylko dla dev/staging (odmowa dla produkcji i niepustej bazy), z kopią przed startem, raportem zgodności i dziennikiem `migration_runs`.
- CI: testy i migracje na SQLite i PostgreSQL 18; `docker-compose.dev.yml` dla programisty.

#### Naprawiono
- Równoległe zapisy wersji projektu i zakładanie projektów mogły dostać ten sam numer (błąd 500 na PostgreSQL) – blokada wiersza.
- Wyszukiwanie w SQLite nie rozpoznawało wielkich polskich liter („Ł” ≠ „ł”).

## [0.2.0] – 2026-12-05 (etap 1 zaakceptowany przez Karola)

### Etap 1 – stabilizacja (2026-12-05, gałąź `etap-1`)

#### Dodano
- Kopie zapasowe SQLite: `python -m app.backup create|list|verify|restore` z manifestem (SHA-256, liczby wierszy, sumy projektów), weryfikacją i kopią bezpieczeństwa przed odtworzeniem (C-02).
- Moduł konfiguracji `app/config.py` i `backend/.env.example`; walidacja przy starcie (H-04, L-08).
- Flaga `ENABLED_MARKETS` (domyślnie `PL`) i `/api/app-config`; rynek DE i EUR wyłączone bez usuwania kodu i danych (D-02 a).
- Wymuszona zmiana hasła (`users.must_change_password`, migracja `c7a1a15554f6`) po haśle startowym, haśle `Admin12345` lub resecie przez administratora.
- Blokada oferty z brakującymi cenami (świadome obejście „Generuj mimo braków cen”), ostrzeżenia o sprzęcie bez ceny (M-02).
- Testy: złote silnika (8 przypadków z 0.1.0), aktualizacja bazy 0.1.0, kopie, hasła, rynki, walidacja, eksporty, GET bez zapisu; Vitest we frontendzie. CI w GitHub Actions.

#### Zmieniono
- `start.bat`: przy każdym starcie kopia bazy i migracje (C-03); losowy `SECRET_KEY` w `backend/.env` i losowe hasło startowe zamiast stałych wartości (H-04).
- Dashboard sumuje tylko PLN (H-03). Daty w API z offsetem UTC (M-05).
- Zakresy liczb według typów NUMERIC, współczynniki 0–10 (M-04, H-07). Hasła: min. 10 znaków, nie tylko litery lub cyfry.
- Eksporty XLSX/CSV nie wykonują formuł (M-06). GET nie zapisuje do bazy (M-16). „Nowy z projektu” kopiuje ustawienia jak „Duplikuj” (L-05).
- Rozbicie kosztów w ofercie tylko dla administratora i kosztorysanta (H-02).
- react-router-dom 6.30 → 7.18.7 (M-20).

#### Przegląd końcowy etapu 1
- Migracje jako osobny krok: `python -m app.migrate` (status/check/upgrade, jedna głowa, odmowa przy nieznanej wersji bazy, blokada równoczesnych migracji, kopia SQLite przed migracją). Aplikacja nie migruje, tylko sprawdza schemat (`SCHEMA_CHECK`); `/api/health` sprawdza bazę i schemat.
- Unieważnianie sesji (`users.token_version`, migracja `c87f11fb4c82`) po zmianie/resecie hasła, dezaktywacji i zmianie roli; zmiana hasła zwraca nowy token.
- Hasło startowe nie trafia do `start.log`; plik z hasłem usuwany po zmianie hasła.
- Parser `.env`: `export`, komentarze w linii, cudzysłowy, błędy z numerem linii.
- Produkcja (D-07 b): `app.seed` odmawia danych DEMO, adresów example.com i stałego hasła.
- Kosztorysy referencyjne: format, szablon XLSX, konwersja, raport różnic (`tests/reference`, `docs/reference-cases`).
- 12 syntetycznych kosztorysów referencyjnych S02–S13 z fikcyjnymi cenami (JSON + wypełnione szablony XLSX), wynik oczekiwany z rachunku kontrolnego niezależnego od silnika; wszystkie zgodne co do grosza. Nie zastępują kosztorysów rzeczywistych (E1-10b otwarte).
- Ćwiczenie odtworzenia kopii (`docs/audit/backup_restore_drill.py`), test przepływu E2E przez API.
- Dokumenty: BACKUP_AND_RECOVERY, EMPLOYEE_ROLE_SECURITY_SPEC; aktualizacja DEPLOYMENT_GUIDE, MIGRATION_PLAN, SECURITY_REPORT, TESTING_REPORT.

Algorytmy kalkulacji bez zmian (testy złote co do grosza).

### Dodano (dokumentacja, 2026-12-05)
- Audyt MVP: `MASTER_AUDIT.md` (3 CRITICAL, 8 HIGH, 19 MEDIUM, 10 LOW).
- Plan rozwoju `PRODUCT_ROADMAP.md` (12 etapów) i rejestr zadań `PROJECT_TASKS.md`.
- `TECHNICAL_DOCUMENTATION.md`, `DATABASE_SCHEMA.md` i `API_DOCUMENTATION.md` (dwa ostatnie wygenerowane z kodu), `TESTING_REPORT.md`, `SECURITY_REPORT.md`, `DEPLOYMENT_GUIDE.md`.
- Skrypt testów celowanych `docs/audit/probe.py`.

- Audyt rozszerzony o cel SaaS (rynek PL, wiele firm): `PROJECT_AUDIT.md`, `CURRENT_ARCHITECTURE.md`, `TARGET_ARCHITECTURE.md`, `MIGRATION_PLAN.md`, `SECURITY_PLAN.md`, `TECHNICAL_DECISIONS.md`, `IMPLEMENTATION_STATUS.md`; nowe problemy H-09 i M-20; roadmapa v2 według etapów 0–8.

Kod aplikacji bez zmian (etap 0).

## [0.1.0] – 2026-12-01

### Dodano
- MVP: logowanie i role, projekty z sekcjami i pozycjami, silnik kalkulacji (M/R/S/T/D, narzuty kolejne, ceny stałe, ryczałt, VAT, ekipa), biblioteki materiałów z historią cen, normy robocizny, zestawy montażowe, szablony, wersje i porównania, warianty, kalkulatory przewodów i rozdzielnicy, oferty PDF (PL/DE), eksport XLSX, dashboard, dziennik zdarzeń, eksport JSON.
- 34 testy automatyczne, projekt demo zweryfikowany ręcznym przeliczeniem.
- `start.bat` do uruchomienia na Windows z SQLite.
