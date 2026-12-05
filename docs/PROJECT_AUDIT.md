# PROJECT_AUDIT – Etap 0: audyt techniczny pod SaaS

Data: 2026-12-05. Wersja: MVP 0.1.0 (archiwum `wyceny-mvp.tar.gz`). Kod nie był zmieniany.
Ten dokument odpowiada na pytania z sekcji 5 i 17 master promptu. Rejestr problemów z klasyfikacją CRITICAL/HIGH/MEDIUM/LOW, dowodami i rozwiązaniami jest w **MASTER_AUDIT.md** (identyfikatory C-, H-, M-, L-). Wyniki testów: TESTING_REPORT.md.

**Cel docelowy (z master promptu):** SaaS w przeglądarce, rynek polski, PLN, wiele niezależnych firm w jednej aplikacji, użytkownik może należeć do kilku firm, PostgreSQL z RLS, Docker, storage S3, hosting w UE.

---

## 1. Obecny stack

| Warstwa | Stan rzeczywisty |
|---|---|
| Frontend | React 19.3, **TypeScript 7.0 już jest** (migracja z JS niepotrzebna), Vite 8.4, Mantine 7.17 (UI), TanStack Query 5 (dane z serwera), React Router 6.30, Recharts 2 |
| Backend | Python 3.12, **FastAPI 0.165**, Uvicorn 0.54, Pydantic 2.13 (walidacja), SQLAlchemy 2.1 (ORM, brak surowego SQL), Alembic 1.20 (migracje), PyJWT, bcrypt, ReportLab (PDF), openpyxl (XLSX) |
| Baza | SQLite w instalacji lokalnej i testach. PostgreSQL 16 przewidziany w README i `docker-compose.yml`, ale **nigdy nie testowany** |
| Uruchamianie | `start.bat` (Windows, venv Python 3.12, SQLite, `127.0.0.1:8000`, backend serwuje zbudowany frontend) |
| Testy | pytest: 34 testy backendu (silnik, API, projekt demo). Frontend: brak testów |
| Repozytorium | brak Git – kod istnieje jako archiwum w plikach projektu |

**Aktualność zależności (2026-12-05):** backend – drobne poprawki dostępne (FastAPI 0.165.2, SQLAlchemy 2.1.10 itd.), `pip-audit`: brak znanych podatności. Frontend – Mantine 7 → 9 i React Router 6 → 7 to nowe wersje główne. `npm audit`: React Router 6 ma podatności 1 high i 1 moderate (MASTER_AUDIT M-20).

Wniosek: stack jest zgodny z preferencjami z master promptu (React + TS, Python, ORM z Alembic). **Nie ma powodu do zmiany frameworków** (TECHNICAL_DECISIONS ADR-001).

## 2. Frontend (sekcja 5A)

| Pytanie | Stan |
|---|---|
| Struktura katalogów | `src/pages/*` (11 stron), `src/pages/project/*Tab.tsx` (zakładki edytora: kalkulatory, oferta, ustawienia, wersje), `src/components` (CrudPage, Editable), `src/api.ts` (klient API) |
| Routing | React Router 6, ścieżki po polsku (`/projekty/:id`, `/materialy`, …). Strony za `RequireAuth`, który sprawdza `/api/auth/me` |
| Zarządzanie stanem | brak globalnego magazynu. Stan serwera w TanStack Query (30 mutacji z `invalidateQueries`), stan formularzy lokalnie w `useState` |
| Komunikacja z backendem | `fetch` przez `api()` w `api.ts`, nagłówek `Authorization: Bearer`, przy 401 wylogowanie i przekierowanie na `/login`. Pliki przez `download()` (blob) |
| Obsługa błędów | `ApiError` + powiadomienia Mantine z komunikatem z backendu (`detail`). Brak granic błędów React (error boundary) |
| Walidacja formularzy | minimalna po stronie UI (pola `required`, `NumberInput`). **Właściwa walidacja jest w backendzie** (Pydantic), co jest poprawne, ale komunikaty pojawiają się dopiero po wysłaniu |
| Przechowywanie danych | token JWT w `localStorage` (`wyceny_token`), motyw w `localStorage`. Żadnych danych biznesowych w przeglądarce |
| Testy | **brak** |
| Logika biznesowa | **brak obliczeń we frontendzie** – UI wyświetla wynik z API. To duży plus przy migracji |

Problemy frontendu: H-06 (brak testów), M-05 (godziny), M-07 (konflikty edycji), M-20 (React Router), L-01 (paczka 1,18 MB), L-02, L-06.

## 3. Backend (sekcja 5B)

| Pytanie | Stan |
|---|---|
| Framework / wersja | FastAPI 0.165 na Python 3.12 |
| Struktura | modularny monolit: `routers/` (auth, settings, materials, library, projects, offers) → `services/` (estimate, catalog, versions) → `engine/` (czysta logika) i `exports/` (PDF, XLSX) → `models.py` (ORM) |
| Endpointy | 98 operacji na 68 ścieżkach (API_DOCUMENTATION.md, wygenerowane z kodu) |
| Uwierzytelnianie | login e-mail + hasło (bcrypt), JWT HS256 ważny 12 h, brak odświeżania i unieważniania |
| Sesje | bezstanowe (tylko JWT), brak wylogowania po stronie serwera |
| Autoryzacja | role `admin` / `estimator` / `viewer` jako zależności FastAPI. **Brak kontroli „czyj to zasób”** – w jednej firmie nie było takiej potrzeby, w SaaS to podstawa (C-01) |
| ORM / SQL | wyłącznie SQLAlchemy ORM, zapytania parametryzowane. Brak surowego SQL |
| Logika kalkulacji | wydzielona w `engine/`, opis w §6 |
| Walidacja | Pydantic na wejściu, część ograniczeń (`ge=0`, wzorce). Luki: współczynniki projektu bez zakresów (M-04), brak limitów wielkości liczb (H-07) |
| Obsługa błędów | `ValueError` → 422 z komunikatem, pozostałe → 500 z ogólnym komunikatem i logiem. Transakcje: jeden `commit` na żądanie |
| Testy | 34 (20 silnik, 13 API, 1 projekt demo), pokrycie linii 82% |

## 4. Baza danych (sekcja 5C)

Pełny schemat: DATABASE_SCHEMA.md (wygenerowany z modeli, zgodny z migracją).

- **24 tabele:** `users`, `company_settings`, `markets`, `clients`, `suppliers`, `manufacturers`, `material_categories`, `materials`, `material_prices`, `labor_trades`, `labor_norms`, `difficulty_factors`, `assemblies`, `assembly_materials`, `assembly_labor`, `assembly_equipment`, `projects`, `project_sections`, `estimate_items`, `item_components`, `project_versions`, `offers`, `project_templates`, `audit_log`.
- **Relacje:** klient 1–N projekty; projekt 1–N sekcje 1–N pozycje 1–N składniki (snapshot); projekt 1–N wersje 1–N oferty; materiał 1–N ceny N–1 dostawca; zestaw 1–N materiały/robocizna/sprzęt. Składniki pozycji wskazują materiał i normę tylko informacyjnie (`ON DELETE SET NULL`).
- **Indeksy:** klucze główne, unikalności (`users.email`, `materials.code`, `labor_norms.code`, `assemblies.code`, `suppliers.name`, `projects.number`, `(project_id, number)` wersji, `(name, market)` stawek) i indeksy na kluczach obcych dzieci projektu, `audit_log.ts/project_id/entity_id`, `materials.name`, `projects.name/variant_group`. Brak indeksów pod wyszukiwanie tekstowe (`ILIKE '%…%'`) – w PostgreSQL wystarczy `pg_trgm`.
- **Ograniczenia:** klucze obce włączone także w SQLite (`PRAGMA foreign_keys=ON`). Brak ograniczeń `CHECK` (np. ilość ≥ 0 jest pilnowana tylko w API).
- **Kwoty:** w modelu `NUMERIC(14,2)` (kwoty), `NUMERIC(14,4)` (ceny, ilości), `NUMERIC(8,4)` (procenty). **W SQLite fizycznie zapisywane jako `REAL`** (binarne double), odczytywane jako `Decimal` z zaokrągleniem do skali. Silnik liczy na `Decimal` (MASTER_AUDIT H-09). Zapisy wersji (JSON) trzymają kwoty jako tekst – dokładnie.
- **Użytkownicy ↔ projekty ↔ kosztorysy:** użytkownik jest tylko „odpowiedzialnym” (`projects.responsible_id`) i autorem wersji/ofert. **Projekt = jeden kosztorys.** Warianty (ekonomiczny/standard/premium) to osobne projekty połączone `variant_group`. Nie ma tabeli `estimates` ani przypisania użytkownika do firmy.
- **Lokalizacja pliku bazy:** `DATABASE_URL=sqlite:///./wyceny.db` jest względny wobec katalogu `backend` (tam `start.bat` robi `cd`). U Karola: `C:\Users\Karol\Documents\wyceny\backend\wyceny.db` według notatek z instalacji. **Nie weryfikowałem tego pliku** na komputerze ani jego zawartości (czy są w nim prawdziwe projekty).

## 5. Infrastruktura (sekcja 5D)

| Pytanie | Stan |
|---|---|
| Uruchamianie | lokalnie `start.bat`. Dev: `uvicorn` + `npm run dev` (proxy `/api`) |
| Pliki konfiguracyjne | `alembic.ini`, `migrations/env.py`, `vite.config.ts`, `docker-compose.yml` (tylko PostgreSQL, hasło `wyceny`), `.gitignore` (wyklucza `*.db`, `.env`) |
| Zmienne środowiskowe | `DATABASE_URL`, `SECRET_KEY`, `TOKEN_HOURS`, `CORS_ORIGINS`, `FRONTEND_DIST`. Brak pliku `.env.example` i walidacji konfiguracji przy starcie |
| Sekrety | `start.bat` wpisuje stały `SECRET_KEY` i hasło `Admin12345` (H-04) |
| Przechowywanie plików | logo firmy w bazie (`company_settings.logo`, BLOB). PDF ofert **nie są zapisywane**, tylko generowane na żądanie (H-01). Brak załączników |
| Kopie zapasowe | eksport JSON z panelu bez logo i haseł, **bez funkcji odtwarzania**. Dla SQLite brak procedury (C-02). README opisuje `pg_dump` |
| Aktualizacje | migracje uruchamiane tylko przy pierwszym starcie (C-03) |
| Monitoring / logi | tylko stdout uvicorna (H-08, M-15) |

## 6. Silnik kalkulacyjny i logika biznesowa (sekcja 5E)

Kod: `backend/app/engine/` – czysty Python, bez bazy i HTTP, wszystko na `Decimal`, zaokrąglanie `ROUND_HALF_UP`. Jedyny adapter: `services/estimate.py`. Wszystkie wyniki (API, PDF, XLSX, wersje, porównania, dashboard) idą tą samą ścieżką.

| Element | Jak liczy (stan kodu) | Ocena |
|---|---|---|
| Materiały | `ilość pozycji × ilość na jednostkę × (1 + zapas%) × cena zakupu`. Cena z chwili dodania (snapshot): preferowany dostawca projektu, inaczej najniższa aktualna cena w walucie projektu | poprawne. Brak informacji o wieku ceny (M-17) |
| Robocizna | czas na jednostkę = czas dla poziomu trudności (jeśli zdefiniowany) albo norma × współczynnik poziomu; × iloczyn współczynników warunków (każdy raz); ÷ wydajność ekipy; × ilość × stawka zawodu dla rynku projektu | poprawne. Brak walidacji współczynników w projekcie (M-04) |
| Sprzęt, transport, inne | ilość × koszt jednostkowy, składniki S, T, D | brak ostrzeżenia, gdy koszt sprzętu = 0 z powodu innej waluty (M-02) |
| Koszty bezpośrednie | M, R, S, T, D zaokrąglane do grosza na poziomie pozycji, sumy sekcji i projektu = sumy pozycji | poprawne |
| Narzuty i marże | lista narzutów stosowana kolejno, każdy z podstawą (składniki i/lub wcześniejsze narzuty) i rodzajem `cost`/`profit`. Walidacja blokuje cykle, duplikaty i odwołania do późniejszych narzutów. Gotowe układy: wykonawczy, kosztorysowy PL (Kz, Kp, Z), Kp + rezerwa + marża | poprawne, dobrze przetestowane. Pozycje z ceną stałą nie ponoszą narzutów kosztowych w marży (M-01) |
| Rabaty | ujemny procent narzutu = rabat. Rabat dostawcy przelicza cenę katalogową na cenę zakupu przy dodawaniu ceny | poprawne |
| Cena jednostkowa | `zaokr((koszty bezpośrednie + udziały w narzutach) / ilość)`, wartość = cena × ilość, różnica z zaokrągleń pokazywana jawnie | poprawne |
| Metody | szczegółowa, uproszczona, ryczałtowa (korekta do kwoty ryczałtu), według cen jednostkowych, indywidualna | poprawne |
| VAT | **jedna stawka na projekt**, od ceny netto projektu, HALF_UP | brak VAT mieszanego 8/23 (H-05). `materials.vat_rate` nieużywane |
| Zaokrąglenia | HALF_UP do 0,01 (kwoty) i 0,0001 (godziny). Wyjątek: czas realizacji (L-04) | poprawne |
| Kalkulatory | przewody (trasa, odgałęzienia, zejścia, zapasy, rezerwa, mocowania), rozdzielnica (moduły, rezerwa, obudowy) – tylko ilości, koszty przez zwykłe pozycje | robocizna od długości z zapasem (M-13) |
| Dokumenty | PDF oferty (szczegółowa / uproszczona, PL/DE, logo, warunki, koszty ukryte domyślnie), XLSX kosztorysu wewnętrznego (4 arkusze) | PDF nie jest archiwizowany (H-01), formuły w XLSX (M-06) |
| Historia zmian | `audit_log` (każda zmiana, dane usuniętych pozycji), wersje projektu (pełny JSON + sumy), przywracanie z automatyczną kopią, porównanie wersji. Zmiana biblioteki nie zmienia wyceny (snapshot w `item_components`) | dobre podstawy pod etap 5. Brak historii zestawów (M-09), brak blokady po zatwierdzeniu (M-12) |

**Testy silnika:** 20 testów jednostkowych + projekt demo przeliczony ręcznie (zgodny co do grosza). To jest podstawa testów porównawczych wymaganych przez zasadę 4 („nie zmieniaj algorytmów bez testów porównawczych”). W etapie 1 dochodzą testy „złote”: zapis wyników wszystkich projektów z obecnej bazy i porównanie po każdej zmianie technicznej.

## 7. Najważniejsze problemy techniczne (skrót)

Pełna lista: MASTER_AUDIT.md (3 CRITICAL, 9 HIGH, 20 MEDIUM, 10 LOW).

1. **C-01** brak modelu firm i członkostwa – fundament SaaS.
2. **C-02** brak odtwarzalnej kopii, **C-03** aktualizacja nie uruchamia migracji – ryzyko utraty danych już dziś.
3. **H-01** oferta nie jest zamrożona (PDF generowany od nowa z bieżących danych firmy).
4. **H-02** rola podglądu ujawnia koszty w ofercie, **H-04** stałe sekrety w `start.bat`, **M-14** brak limitu logowań i unieważniania tokenów.
5. **H-07 / H-09** brak testów na PostgreSQL, kwoty w SQLite jako double.
6. **H-05** brak VAT mieszanego 8/23.
7. **H-06** brak testów frontendu, E2E i CI.
8. **H-08** brak infrastruktury produkcyjnej, monitoringu i procedur.

## 8. Funkcje szczególnie ryzykowne przy migracji

| Funkcja | Dlaczego ryzykowna | Zabezpieczenie |
|---|---|---|
| Wersje projektu (`project_versions.data`) | JSON zawiera identyfikatory klientów, materiałów, norm i pozycji z obecnej bazy. Przy zmianie identyfikatorów lub dodaniu `tenant_id` odwołania mogą wskazywać cudze rekordy | zachować identyfikatory przy migracji, wersje traktować jako dane historyczne (bez rozwiązywania odwołań poza firmą), test odtworzenia każdej wersji po migracji |
| Snapshot cen w pozycjach | to on gwarantuje niezmienność wycen. Błąd w migracji zmieni historyczne kwoty | porównanie sum każdego projektu i każdej wersji przed i po migracji (co do grosza) |
| Kwoty w SQLite (REAL) | konwersja do `NUMERIC` musi kwantyzować do skali kolumny | odczyt jako `Decimal`, kwantyzacja, raport rozbieżności (H-09) |
| Oferty | dziś PDF jest generowany od nowa. Po migracji „stare” oferty dalej nie mają oryginału | oznaczyć istniejące oferty jako „odtworzone z wersji”, archiwizować PDF od dnia wdrożenia (H-01) |
| Numeracja projektów i ofert | unikalność globalna (`projects.number`), w SaaS musi być per firma | unikalność `(tenant_id, number)`, migracja zachowuje numery |
| Unikalne kody bibliotek | `materials.code`, `assemblies.code`, `labor_norms.code`, `suppliers.name` globalnie unikalne | unikalności złożone z `tenant_id` |
| Ustawienia firmy | singleton `company_settings.id = 1`, logo w bazie | przeniesienie do `tenant_settings`, logo do S3 |
| Słowniki globalne | `markets` (PL, DE) i `difficulty_factors` (klucz główny = kod) | współczynniki per firma (klucz `(tenant_id, code)`), rynek PL jako jedyny aktywny (decyzja D-02) |
| Szablony | `project_templates.data` odwołuje się do kodów zestawów | kody zestawów rozwiązywane w obrębie firmy |
| Stawki robocizny | wiązane z normą przez nazwę zawodu (tekst) | FK do stawek w ramach firmy (L-09) |
| Projekty DE / EUR w bazie | cel to rynek PL i PLN | decyzja D-02: zachować jako dane archiwalne |
| Dziennik zdarzeń | bez FK do projektów, z danymi usuniętych pozycji (dane osobowe klientów w JSON) | dodać `tenant_id`, uwzględnić w retencji RODO |
| Uprawnienia | dziś 3 role globalne, docelowo 4 role per członkostwo w firmie | mapowanie ról (decyzja D-03) i testy uprawnień dla każdego endpointu |

## 9. Podsumowanie oceny

MVP jest dobrą podstawą: obliczenia są wydzielone i przetestowane, frontend nie liczy niczego sam, ORM i Alembic są już na miejscu. Główna praca to **dodanie warstwy firm i członkostwa, przeniesienie na PostgreSQL z RLS, archiwizacja dokumentów i infrastruktura**, a nie przepisywanie aplikacji. Docelowa architektura: TARGET_ARCHITECTURE.md. Kolejność i nakład: PRODUCT_ROADMAP.md. Decyzje do akceptacji: TECHNICAL_DECISIONS.md §2.
