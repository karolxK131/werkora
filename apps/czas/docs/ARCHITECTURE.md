# ARCHITECTURE – System zarządzania pracownikami

Wersja: 0.1 (etap 1, projekt do akceptacji) · 2026-12-05
Dokumenty powiązane: `DATABASE_SCHEMA.md`, `API_SPECIFICATION.md`, `TIME_TRACKING_DESIGN.md`, `CURRENCY_DESIGN.md`, `IMPLEMENTATION_PLAN.md`.

---

## 1. Audyt poprzedniego programu („Wyceny Elektryczne”, repo `karolxK131/wyceny`)

Stan audytowany: `main` @ `41057ce` (v0.5.0, etap 4a, 2026-12-05). Testy backendu uruchomione podczas audytu: **633 zaliczone, 25 pominiętych (SQLite)** – zgodnie z raportem w `docs/IMPLEMENTATION_STATUS.md`.

### 1.1. Technologie (zweryfikowane w kodzie)

| Obszar | Wyceny | Nowy system |
|---|---|---|
| Język backendu | Python 3.12 | **bez zmian** |
| Framework | FastAPI 0.165, Pydantic 2 | **bez zmian** |
| ORM / migracje | SQLAlchemy 2.1 (typowane `Mapped[...]`), Alembic, osobne polecenie `python -m app.migrate` z blokadą | **bez zmian** (przenosimy `migrate.py` i `migrations/env.py` z blokadą doradczą) |
| Baza | PostgreSQL 16–18 + SQLite (lokalnie, testy) | **tylko PostgreSQL** (patrz ADR-03) |
| Frontend | React 19, TypeScript, Vite, Mantine 7, React Query 5, React Router 7, dayjs, Recharts | **bez zmian** |
| Testy | pytest + TestClient, testy złote/referencyjne silnika, macierz trasa × rola, Vitest + Testing Library | **bez zmian** – testy referencyjne dla obliczeń czasu pracy i kosztów |
| Jakość | oxlint (frontend), `alembic check` w CI, pip-audit, npm audit | j.w. + **ruff** dla Pythona (w wycenach brak lintera backendu) |
| CI | GitHub Actions: macierz sqlite / postgres / postgres-rls, migracje upgrade→check→downgrade→upgrade | GitHub Actions: postgres, ta sama kontrola migracji |
| Eksporty | openpyxl (XLSX), reportlab + DejaVu (PDF), `exports/safe.py` (ochrona przed CSV/formula injection) | **przenosimy 1:1** |
| Kontenery | tylko `docker-compose.yml` z bazą, brak obrazu aplikacji | **Dockerfile aplikacji + compose (app, worker, db, minio)** |
| Pliki | logo w bazie (`LargeBinary`), S3 tylko w planach (ADR-009) | **S3-compatible od początku** |

### 1.2. Co przenosimy (sprawdzone rozwiązania)

1. **Konfiguracja** (`app/config.py`): walidacja zmiennych przy starcie, `APP_ENV`, produkcja wymaga silnego `SECRET_KEY`. Błędna konfiguracja zatrzymuje start.
2. **Uwierzytelnianie z etapu 4a**: sesje po stronie serwera w cookie `HttpOnly` + `SameSite=Lax`, CSRF double-submit (`X-CSRF-Token`), `token_version` (zmiana hasła kończy sesje), „wyloguj wszędzie”, limit prób logowania (tabela `login_attempts` z kluczami HMAC), polityka haseł (min. 12 znaków, lista popularnych haseł), wymuszona zmiana hasła startowego.
3. **Uprawnienia w jednym miejscu** (`app/permissions.py`, zależność `require(perm)`) i zasada „domyślnie odmowa”.
4. **Dziennik zdarzeń** (`audit_log`, funkcja `audit(...)`).
5. **Typy danych**: `UTCDateTime` (znaczniki czasu zawsze w UTC ze strefą), stałe `MONEY = Numeric(14,2)`, `PRICE = Numeric(14,4)`; kwoty wyłącznie `Decimal`.
6. **Migracje jako osobny krok wdrożenia** – aplikacja nigdy nie zmienia schematu przy starcie, tylko sprawdza zgodność.
7. **Testy referencyjne** (odpowiednik „złotych” testów silnika): ręcznie przeliczone przypadki ewidencji czasu i kosztów, porównywane co do minuty i grosza.
8. **Macierz testów trasa × rola** – generowana z listy tras, każda nowa trasa automatycznie wpada do testu uprawnień.
9. **Frontend**: `api.ts` z obsługą CSRF i błędów, React Query, komponent `CrudPage`, tryb ciemny, polskie komunikaty.

### 1.3. Czego nie powielamy (wnioski z audytu)

| Obserwacja w wycenach | Skutek | Decyzja dla nowego systemu |
|---|---|---|
| Logika biznesowa i schematy Pydantic w routerach (`routers/projects.py` – 1017 linii, 39 klas `BaseModel` rozsianych po routerach) | trudne testowanie i przegląd | każdy moduł: `models.py` / `schemas.py` / `service.py` / `router.py`; router tylko mapuje HTTP ↔ serwis |
| Podwójna obsługa SQLite i PostgreSQL (osobne testy zgodności, warianty JSON/JSONB, obejścia `lower()`) | koszt utrzymania, ukryte różnice | tylko PostgreSQL, testy na PostgreSQL w Dockerze |
| Multi-tenancy dobudowana później (cały etap 3: `tenant_id` w 21 tabelach, RLS, migracja danych) | najdroższy etap projektu | `company_id` w tabelach danych **od pierwszej migracji**, ale bez RLS, przełączania firm i członkostw (ADR-02) |
| Ochrona pól kosztowych przez middleware z listą dozwolonych pól (retrofit dla roli Pracownik) | działa, ale jest pośrednia | jawne schematy odpowiedzi per poziom dostępu (np. `EmployeeOut` vs `EmployeeWithPayOut`) + test, że rola bez uprawnienia `pay` nie dostaje pól płacowych |
| Duże strony frontendu (`ProjectEditor.tsx` 844 linie), brak podziału kodu | wolniejsze ładowanie na telefonie | strony per moduł, `React.lazy` dla tras, widok pracownika mobile-first |
| Brak obrazu Docker aplikacji, start przez `start.bat` | instalacja lokalna na jednym komputerze | system z założenia sieciowy (pracownicy z telefonów) → Docker na serwerze |
| `backend/.coverage` w repozytorium | drobne | `.gitignore` od początku |
| 30 dokumentów w `docs/` (3,3 tys. linii) | trudno utrzymać aktualność | kilka dokumentów żywych (te z etapu 1 + `CHANGELOG.md`, `DEPLOYMENT.md`), decyzje jako krótkie ADR na końcu tego pliku |

### 1.4. Ocena

Wyceny to dojrzały, dobrze przetestowany projekt z solidnymi standardami bezpieczeństwa. Nowy system powinien przejąć jego stack i najlepsze moduły wspólne (auth, uprawnienia, dziennik, eksporty, migracje), ale z czystszą organizacją modułów i bez kosztów, które wyceny poniosły za obsługę SQLite i późne dodanie wielu firm. Kodu silnika kosztorysowego nie przenosimy – nie ma związku z nową domeną.

**Rekomendacja w sprawie kodu wspólnego:** skopiować (nie współdzielić pakietem) moduły `config`, `auth`, `passwords`, `permissions` (szkielet), `audit`, `exports/safe`, `exports/pdf` (fonty), `migrate`, `UTCDateTime`. Wspólna biblioteka dla dwóch repozytoriów jednego właściciela to dodatkowa praca wydawnicza bez realnej korzyści na tym etapie.

---

## 2. Założenia architektoniczne

- **Modularny monolit**: jedna aplikacja FastAPI, jeden obraz Docker, jedna baza PostgreSQL. Moduły komunikują się przez funkcje serwisów, nie przez importy modeli innych modułów w routerach.
- **Osobne repozytorium i baza** (proponowana nazwa repo: `kadry-czas` – do decyzji Karola).
- **Jedna firma teraz, gotowość na wiele później**: patrz §6.
- **Interfejs po polsku**, waluta raportowa **PLN**, strefa czasowa firmy **Europe/Warsaw**.
- **Bez mikroserwisów, kolejek (Redis/Celery) i Kubernetes.** Zadania cykliczne (kursy NBP, przypomnienia) wykonuje proces `worker` z tego samego obrazu.
- **System nie jest programem płacowym**: nie liczy netto, PIT, ZUS ani list płac. Liczy czas pracy, salda urlopów i koszty operacyjne.

## 3. Komponenty wdrożeniowe

```
                ┌────────────────────────── serwer (VPS, Docker Compose) ───────────────────────────┐
 przeglądarka   │  caddy (TLS, HTTP/2)  ──►  app: uvicorn + FastAPI  (serwuje też frontend/dist)    │
 (telefon / PC) │                                │                                                   │
                │                                ├──► PostgreSQL 18  (wolumen + kopie pg_dump/PITR)  │
                │  worker: python -m app.jobs ───┤                                                   │
                │   (kursy NBP, przypomnienia,   └──► S3-compatible (MinIO lokalnie / dostawca S3)   │
                │    blokady okresów)                                                                │
                └───────────────────────────────────────────────────────────────────────────────────┘
                           ▲ API NBP (https://api.nbp.pl)        ▲ SMTP / dostawca e-mail (powiadomienia)
```

| Kontener | Rola | Uwagi |
|---|---|---|
| `app` | API + statyczny frontend | 2 procesy uvicorn wystarczą dla jednej firmy (do ok. 200 pracowników) |
| `worker` | harmonogram zadań (APScheduler w jednym procesie albo pętla z `cron`-podobnym rozkładem) | to samo źródło, inny punkt wejścia; zadania idempotentne |
| `db` | PostgreSQL 18 | kopie: codzienny `pg_dump` + WAL (PITR) u dostawcy lub `pgbackrest` |
| `minio` / S3 | zdjęcia, załączniki, wygenerowane PDF | prefiks `companies/{company_id}/...`; dostęp tylko przez podpisane URL z backendu |
| `caddy` | TLS (Let's Encrypt), nagłówki bezpieczeństwa | opcjonalnie zastąpiony przez proxy dostawcy |

Środowiska: `development` (compose z Mailpit i MinIO), `test` (CI), `production`.

## 4. Moduły backendu

```
backend/app/
  core/          config, db, security (sesje, CSRF, hasła), permissions, audit, files (S3), time utils, money
  org/           firma, zespoły, stanowiska, kalendarz świąt, harmonogramy (wzorce pracy)
  employees/     kartoteka, umowy i warunki zatrudnienia (z datą obowiązywania), historia
  pay/           warunki wynagrodzenia (kwota, waluta, rodzaj, jednostka), szacunek kosztu pracodawcy
  currency/      waluty ISO 4217, kursy NBP, polityka kursu, przeliczenia
  timesheets/    tygodniowe karty, przydział godzin do projektów, statusy, korekty, blokady okresów
  worktime/      reguły czasu pracy (normy, nadgodziny, pora nocna, odpoczynki), miesięczna ewidencja
  leave/         rodzaje nieobecności, uprawnienia (limity), wnioski, salda, kalendarz
  projects/      projekty, członkowie, zadania, komentarze
  costs/         koszty pracy (zamrażane przy blokadzie okresu), raporty kosztów
  travel/        delegacje i wydatki (etap 8)
  reports/       raporty i eksport XLSX/CSV/PDF
  notifications/ powiadomienia w aplikacji + e-mail
  jobs/          zadania workera
```

Każdy moduł: `models.py`, `schemas.py`, `service.py`, `router.py`, `tests/`. Zasady:

- Router nie importuje modeli innych modułów – woła ich serwisy.
- Obliczenia (czas pracy, saldo urlopu, koszt, przeliczenie walut) to **czyste funkcje** bez dostępu do bazy (`worktime/rules.py`, `leave/accrual.py`, `costs/calc.py`, `currency/convert.py`), testowane przypadkami referencyjnymi – tak jak `engine/` w wycenach.
- Zapisy zmieniające dane historyczne zawsze przez serwis, który zapisuje rewizję/dziennik.

## 5. Frontend

```
frontend/src/
  api/            klient HTTP (z wycen), hooki React Query per moduł
  app/            routing, layout, guardy ról (wygoda – ochrona jest na serwerze)
  modules/
    me/           panel pracownika: tydzień, historia, urlopy, zadania, powiadomienia (mobile-first)
    timesheets/   zatwierdzanie kart, blokady okresów
    employees/    kartoteka, warunki, historia
    leave/        wnioski, kalendarz, salda
    projects/     projekty, zadania (lista + Kanban)
    costs/        raporty kosztów
    reports/      raporty i eksport
    admin/        dashboard, użytkownicy, ustawienia
  components/     wspólne (CrudPage z wycen, TimeInput, MoneyCell, StatusBadge)
```

**Panel pracownika jest najważniejszym ekranem.** Wymagania:

- na telefonie tydzień jako lista 7 kart dnia (nie szeroka tabela), na komputerze tabela;
- pola godzin z klawiaturą numeryczną, wpis „7” → 07:00, „730” → 07:30;
- przycisk „Kopiuj poprzedni dzień” i „Wypełnij wg harmonogramu” (wstawia godziny z harmonogramu w dni robocze – pracownik tylko poprawia odchylenia);
- suma dnia i tygodnia liczona na żywo (ta sama funkcja co na serwerze – reguły czasu dublujemy w TS tylko do podglądu, decyduje serwer);
- autozapis wersji roboczej;
- działanie przy słabym zasięgu: kolejka zapisów w pamięci przeglądarki z ponowieniem (bez pełnego trybu offline w MVP).

## 6. Przygotowanie do przyszłego SaaS

| Zasada ze specyfikacji | Realizacja |
|---|---|
| Oddziel dane organizacyjne od danych pracowników | tabela `companies` (dane firmy, ustawienia) oddzielona od `employees` i `users`; konto użytkownika ≠ pracownik (konto może nie mieć kartoteki, np. księgowa zewnętrzna) |
| Unikaj globalnych założeń o firmie | ustawienia firmy (pora nocna, okres rozliczeniowy, polityka kursu, strefa czasowa) w `company_settings`, nie w stałych kodu ani zmiennych środowiska |
| Modele gotowe na `company_id` | **`company_id NOT NULL` w każdej tabeli danych od pierwszej migracji** (mixin `CompanyMixin`), w MVP zawsze jedna firma ustawiana w kontekście żądania |
| Unikaj powiązań uniemożliwiających wydzielenie danych | brak globalnych słowników edytowalnych przez firmę (np. rodzaje urlopów, stanowiska mają `company_id`); słowniki prawdziwie globalne tylko: waluty ISO, kursy NBP, święta ustawowe |
| Bez zbędnej abstrakcji | **bez** RLS, przełączania firm, członkostw w wielu firmach, rejestracji i subskrypcji. Unikalności zawsze z `company_id` (np. `UNIQUE(company_id, number)`), żeby późniejsze dodanie firm nie wymagało przebudowy indeksów |

Koszt tej decyzji: jedna kolumna i jeden indeks na tabelę, filtr w serwisach (`where(Model.company_id == ctx.company_id)`). Wyceny pokazały, że dodanie tego później to cały etap pracy.

## 7. Bezpieczeństwo

- Kontrola dostępu **wyłącznie na backendzie**: role (`OWNER`, `ADMIN`, `MANAGER`, `EMPLOYEE`, `ACCOUNTANT`) + zakres danych (własne / zespół / cała firma) + uprawnienie do danych płacowych. Szczegóły: `API_SPECIFICATION.md` §2.
- Zakres zespołu liczony w jednym miejscu: `employees.service.visible_employee_ids(user, at_date)`; każda trasa listująca dane pracowników go używa (test automatyczny sprawdza, że manager nie widzi pracownika spoza zespołu na żadnej trasie).
- Dane osobowe (RODO): minimalizacja – **nie zbieramy PESEL, numeru dowodu ani rachunku bankowego** (system nie jest płacowy). Zdjęcie opcjonalne. Dziennik odczytów danych płacowych (kto oglądał stawki) – lekki wpis w `audit_log`.
- Pliki: tylko przez backend (podpisane URL ważne kilka minut), sprawdzanie typu i rozmiaru, nazwy obiektów losowe (UUID).
- Eksporty CSV/XLSX przez `exports/safe.py` (ochrona przed formułami).
- Nagłówki: CSP, HSTS, `X-Content-Type-Options`, `Referrer-Policy`.
- Kopie zapasowe: codzienny dump + PITR, test odtworzenia przed wdrożeniem produkcyjnym (etap 9).

## 8. Obsługa czasu i liczb

- Znaczniki zdarzeń (`created_at`, `approved_at`) – `timestamptz` w UTC.
- Godziny pracy w karcie – **czas lokalny firmy** (`date` + `time`), bo tak je wpisuje pracownik i tak wymaga ewidencja. Przejścia czas letni/zimowy obsługuje `worktime/rules.py` (zmiana o 1 h w nocy z soboty na niedzielę – liczone przez `zoneinfo`).
- Czas pracy przechowywany jako **liczba całkowita minut** (dokładny, bez zaokrągleń). Prezentacja „8,5 h” lub „8:30”.
- Kwoty: `NUMERIC(14,2)`, stawki i kursy `NUMERIC(14,4)` / `NUMERIC(12,6)`, obliczenia w `Decimal`, zaokrąglenie `ROUND_HALF_UP` tylko na końcu (wynik w walucie). Szczegóły: `CURRENCY_DESIGN.md`.

## 9. Decyzje architektoniczne (ADR) – do akceptacji

| Nr | Decyzja | Uzasadnienie | Status |
|---|---|---|---|
| ADR-01 | Stack jak w wycenach: FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL, React 19 + TS + Mantine 7 + React Query | zgodność standardów, ponowne użycie modułów, znany zespołowi | proponowana |
| ADR-02 | `company_id` od pierwszej migracji, bez RLS i bez przełączania firm | tanio teraz, drogo później (lekcja z etapu 3 wycen) | **do decyzji Karola** |
| ADR-03 | Tylko PostgreSQL (bez SQLite, także w testach) | system sieciowy; eliminuje podwójne testy i obejścia | **do decyzji Karola** |
| ADR-04 | Modularny monolit + proces `worker`, bez kolejek | jedna firma, mała skala; zadania idempotentne | proponowana |
| ADR-05 | Sesje w cookie HttpOnly + CSRF (kod z etapu 4a wycen) | sprawdzone, możliwość unieważniania sesji | proponowana |
| ADR-06 | Czas pracy w minutach (int), kwoty w `Decimal` | dokładność, brak błędów zaokrągleń | proponowana |
| ADR-07 | Tygodniowa karta = źródło danych; miesięczna ewidencja = dokument generowany i zamrażany | rozdzielenie wygody wpisu od dokumentu formalnego (spec §5) | proponowana |
| ADR-08 | Koszty pracy zamrażane przy blokadzie okresu (kurs, stawka, wynik) | nowe kursy nie zmieniają zatwierdzonych rozliczeń (spec §7) | proponowana |
| ADR-09 | Pliki w S3-compatible (MinIO w dev) | spec §3; baza mała, kopie proste | proponowana |
| ADR-10 | Hosting: VPS w UE z Docker Compose | pracownicy łączą się z telefonów; dane osobowe w UE | **do decyzji Karola** (dostawca, domena) |
