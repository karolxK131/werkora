# MASTER_AUDIT – audyt MVP „Wyceny Elektryczne”

| | |
|---|---|
| Data audytu | 2026-12-05 |
| Wersja audytowana | archiwum `wyceny-mvp.tar.gz` z 2026-12-01 (API 0.1.0, migracja `12fab7601da0`) |
| Zakres | architektura, kod, baza, backend, frontend, API, silnik kalkulacyjny, UI, bezpieczeństwo, wydajność, funkcjonalności |
| Metoda | przegląd całego kodu (backend ~4,6 tys. linii Python, frontend ~4,4 tys. linii TS/TSX), uruchomienie testów, migracji, buildu i lintera, uruchomienie aplikacji (uvicorn + zbudowany frontend, SQLite, dane demo) i 15 testów celowanych na żywej instancji (skrypt `audit/probe.py`) |
| Zmiany w kodzie | **żadne** – audyt tylko czytał i uruchamiał kod na kopii |
| Aktualizacja | 2026-12-05 (po doprecyzowaniu celu: SaaS na rynek polski, wiele firm w jednej instancji, PostgreSQL): dodano H-09, zmieniono priorytet części H-03 i H-05. Odpowiedzi w nowym układzie: PROJECT_AUDIT.md |

Każdy problem ma: identyfikator, moduł (plik:linia), przyczynę, dowód (jak sprawdzono) i proponowane rozwiązanie. „Potwierdzone testem” oznacza, że błąd odtworzono na działającej aplikacji. Pozostałe wynikają z analizy kodu i są wskazane wprost w źródle.

---

## 1. Podsumowanie

**Ogólna ocena:** solidne MVP z dobrze wydzielonym, przetestowanym silnikiem obliczeń. Nie jest jeszcze gotowe do komercyjnego wdrażania w wielu firmach. Główne przeszkody to brak izolacji firm, brak sprawdzonej procedury kopii i odtwarzania, brak procedury aktualizacji instalacji lokalnej oraz to, że wysłana oferta nie jest zamrożona w całości.

| Klasa | Liczba | Najważniejsze |
|---|---:|---|
| CRITICAL | 3 | brak izolacji firm, brak odtwarzalnej kopii (SQLite), aktualizacja instalacji nie uruchamia migracji |
| HIGH | 9 | kwoty w SQLite zapisywane jako liczby zmiennoprzecinkowe, oferta zmienia się po ponownym pobraniu, podgląd ujawnia koszty, dashboard sumuje PLN i EUR, stały klucz JWT i hasło admina w start.bat, brak VAT mieszanego / §13b, brak testów frontendu i CI, testy tylko na SQLite |
| MEDIUM | 20 | marża pozycji z ceną stałą, ciche zera przy innej walucie sprzętu, przenoszenie pozycji, walidacja współczynników, godziny w UTC, wstrzykiwanie formuł do Excela, brak blokad edycji… |
| LOW | 10 | rozmiar paczki JS, ostrzeżenia lintera, drobne niespójności |

### Co działa dobrze (zweryfikowane)

- **Silnik** (`backend/app/engine`) jest czysty: bez bazy i HTTP, na `Decimal`, `ROUND_HALF_UP`, z jawną różnicą zaokrągleń. Walidacja narzutów blokuje cykle, duplikaty i odwołania do późniejszych narzutów.
- **Jedna ścieżka obliczeń** dla API, PDF, XLSX, wersji i dashboardu (`services/estimate.py`). Frontend niczego nie przelicza.
- **Snapshot cen** w pozycjach (`item_components`): zmiana biblioteki nie zmienia wyceny (test `test_assembly_change_does_not_alter_existing_projects`).
- **Wersje** projektu jako pełne zapisy JSON, przywracanie z automatyczną kopią, porównanie wersji.
- **Testy:** 34/34 zaliczone (Python 3.12, 11,8 s), pokrycie linii backendu 82%, projekt demo zgodny z ręcznym przeliczeniem co do grosza (27 725,08 PLN netto).
- **Migracje:** `alembic upgrade head` na pustej bazie działa, `alembic check` nie wykazuje różnic między modelami a migracją. `render_as_batch` dla SQLite jest włączone.
- **Build frontendu** (TypeScript + Vite) przechodzi bez błędów, linter: 0 błędów, 5 ostrzeżeń.
- Aplikacja startuje, serwuje frontend pod `/`, `/api/health` odpowiada, endpointy bez tokenu zwracają 401.
- 40 równoległych żądań (zapis + odczyt) na SQLite: 40 × 200, brak blokad bazy.

---

## 2. Problemy CRITICAL

### C-01. Brak izolacji danych firm (multi-tenant)
- **Moduł:** `backend/app/models.py` (wszystkie tabele), `routers/*` (wszystkie zapytania), `routers/settings.py:95` (`company()` zawsze rekord `id=1`).
- **Przyczyna:** model zakłada jedną firmę na instalację (ARCHITEKTURA.md §7). Żadna tabela nie ma `company_id`, ustawienia firmy są singletonem, unikalności (`materials.code`, `projects.number`, `suppliers.name`, `labor_norms.code`, `assemblies.code`) są globalne.
- **Skutek:** nie da się obsłużyć wielu klientów w jednej instancji bez ryzyka wycieku danych. Wymóg „izolacja danych poszczególnych firm” z kryteriów gotowości nie jest spełniony.
- **Rozwiązanie:** tabela `companies`, kolumna `company_id` (NOT NULL, FK, indeks) we wszystkich tabelach danych, unikalności złożone `(company_id, code)`, filtr firmy wymuszany w jednym miejscu (zależność FastAPI + sesja z kontekstem firmy), dla PostgreSQL dodatkowo Row Level Security. Migracja danych: istniejąca baza → firma nr 1. Testy izolacji (użytkownik firmy A nie widzi i nie zmienia niczego z firmy B, w tym przez id w URL). Decyzja produktowa do podjęcia: jedna instancja wielofirmowa (SaaS) czy osobna instancja na firmę. Szczegóły: PRODUCT_ROADMAP etap 3, TARGET_ARCHITECTURE §2.

### C-02. Brak odtwarzalnej kopii zapasowej w realnej instalacji (SQLite)
- **Moduł:** `routers/offers.py:209-225` (`/api/admin/backup`), `README.md` „Kopie zapasowe”, `start.bat`.
- **Przyczyna:** kopia z panelu to eksport JSON **bez logo i bez haseł** i **nie ma żadnej funkcji odtwarzania** (`POST /api/admin/restore` → 405, potwierdzone testem). README opisuje tylko `pg_dump`, a instalacja Karola działa na SQLite (`backend\wyceny.db`), dla której nie ma żadnej procedury. Nie ma kopii automatycznych ani testu odtworzenia.
- **Skutek:** awaria dysku lub uszkodzenie pliku bazy oznacza utratę wszystkich projektów i ofert. Kopia, której nie da się odtworzyć, nie jest kopią.
- **Rozwiązanie:** (1) natychmiast: skrypt `backup.bat` wykonujący spójną kopię SQLite (`sqlite3 .backup` lub `VACUUM INTO`) z datą w nazwie, rotacją i opcją harmonogramu Windows; (2) procedura odtworzenia i test odtworzenia w CI; (3) dla PostgreSQL `pg_dump` z harmonogramem i retencją; (4) eksport JSON uzupełnić o logo i wersję schematu albo jasno nazwać go „eksportem danych”, nie kopią. Kryterium: odtworzenie z kopii na czystej maszynie daje identyczne sumy wszystkich projektów.

### C-03. Aktualizacja instalacji lokalnej nie uruchamia migracji
- **Moduł:** `start.bat` (linie `if not exist wyceny.db ( python -m alembic upgrade head ...)`).
- **Przyczyna:** migracje i seed uruchamiają się tylko wtedy, gdy plik bazy nie istnieje. Po podmianie kodu na nowszą wersję ze zmianą schematu aplikacja wystartuje na starej strukturze bazy.
- **Skutek:** pierwsza aktualizacja zmieniająca schemat (np. dodanie `company_id`, VAT mieszany) zakończy się błędami 500 albo wymusi usunięcie bazy, czyli utratę danych. Brak „procedury aktualizacji” z kryteriów gotowości.
- **Rozwiązanie:** w `start.bat` przed startem zawsze: kopia bazy → `alembic upgrade head` → start; seed tylko przy pustej bazie. Dokumentacja procedury aktualizacji i wycofania (przywrócenie kopii sprzed aktualizacji). Test: aktualizacja bazy utworzonej przez wersję 0.1.0 do wersji bieżącej z zachowaniem sum projektów.

---

## 3. Problemy HIGH

### H-01. Wysłana oferta nie jest zamrożona – ponowne pobranie daje inny dokument
- **Moduł:** `routers/offers.py:54-64` (`_render`), `:106-115` (`offer_pdf`), `exports/pdf.py:454-456`.
- **Przyczyna:** PDF nie jest zapisywany. Przy każdym pobraniu jest renderowany od nowa z **bieżących** ustawień firmy (`company(db)`: nazwa, logo, adres, warunki płatności i gwarancji, stopka) i z **bieżących** wariantów. Opcje użyte przy tworzeniu (`reveal_breakdown`, `include_variants`) nie są zapisywane w `offers`. Docstring twierdzi, że „treść się nie zmienia”, co jest nieprawdą.
- **Dowód (potwierdzone testem):** oferta utworzona z ujawnioną strukturą kosztów, potem zmiana nazwy firmy i warunków płatności. Ponowne pobranie: inne bajty, nowa nazwa firmy i nowe warunki w treści, brak sekcji struktury kosztów.
- **Skutek:** firma nie ma dowodu, co dokładnie wysłała klientowi. Ryzyko sporów co do warunków.
- **Rozwiązanie:** zapisywać wygenerowany PDF (plik lub `BYTEA`) z sumą kontrolną SHA-256 i opcjami w tabeli `offers`. Pobranie zwraca zapisany plik. Nowy wygląd tylko jako nowa oferta. Migracja: dla istniejących ofert oznaczyć „PDF odtworzony, niearchiwalny”.

### H-02. Rola „podgląd” może ujawnić wewnętrzne koszty w ofercie
- **Moduł:** `routers/offers.py:106-108`.
- **Przyczyna:** `GET /api/offers/{id}/pdf?reveal_breakdown=true` wymaga tylko zalogowania, nie roli edytora.
- **Dowód (potwierdzone testem):** użytkownik `viewer` dostał 200 i PDF z sekcją „Struktura kosztów”.
- **Rozwiązanie:** parametry `reveal_breakdown` i `include_variants` usunąć z pobierania (po H-01 zbędne). Do czasu poprawki: wymagać roli `editor` przy `reveal_breakdown=true`. Test uprawnień.

### H-03. Panel główny sumuje kwoty w PLN i EUR
- **Priorytet po zmianie celu (rynek tylko PL):** obniżony do MEDIUM dla nowych danych, ale istniejące projekty DE w bazie nadal zafałszowują sumy, dopóki nie zapadnie decyzja co do rynku DE.
- **Moduł:** `routers/offers.py:151-161` (`total()`, `est_revenue`, `est_margin`), `frontend/src/pages/Dashboard.tsx:30`.
- **Przyczyna:** `total_net` projektów jest sumowane bez względu na walutę. Frontend dopisuje tylko etykietę „(waluty mieszane)”.
- **Dowód (potwierdzone testem):** projekt PL 27 725,08 PLN + projekt DE 1 000,00 EUR → `offers_value = 28725.08`.
- **Rozwiązanie:** wszystkie agregaty liczone osobno per waluta (`{"PLN": ..., "EUR": ...}`), UI pokazuje osobne kafelki lub przełącznik rynku. Bez automatycznego przeliczania kursów (zgodnie z założeniem architektury).

### H-04. Stały klucz JWT i znane hasło administratora w start.bat
- **Moduł:** `start.bat` (`set SECRET_KEY=lokalny-klucz-0123...`, `--admin-password Admin12345`), `backend/app/auth.py:18`.
- **Przyczyna:** ten sam klucz podpisu tokenów trafia do każdej instalacji ze skryptu, hasło admina jest jawne i nie trzeba go zmieniać po pierwszym logowaniu.
- **Skutek:** każdy, kto zna skrypt, może podrobić token administratora dowolnej instalacji uruchomionej tym skryptem. Dziś serwer nasłuchuje tylko na 127.0.0.1, co ogranicza ryzyko, ale każde wystawienie w sieci firmowej (np. dla drugiego kosztorysanta) czyni to natychmiast podatnym.
- **Rozwiązanie:** generować losowy klucz przy pierwszym uruchomieniu i zapisywać go w pliku `.env` poza repozytorium; losowe hasło startowe wyświetlane raz i wymuszenie zmiany przy pierwszym logowaniu (`must_change_password`). Aplikacja w trybie produkcyjnym odmawia startu bez `SECRET_KEY` o długości ≥ 32.

### H-05. Brak VAT mieszanego (PL) i odwrotnego obciążenia §13b UStG (DE)
- **Priorytet po zmianie celu:** część PL (VAT mieszany 8/23) pozostaje HIGH. Część DE (§13b) przesunięta na „po decyzji o rynku DE”.
- **Moduł:** `engine/calc.py:522-524` (jedna stawka `vat_rate` na projekt), `models.py:150` (`materials.vat_rate` istnieje, ale nie jest używane), `exports/pdf.py:418-422`.
- **Przyczyna:** silnik liczy VAT jedną stawką od całej ceny netto.
- **Skutek:** w Polsce stawka 8% dla budownictwa objętego społecznym programem mieszkaniowym dotyczy budynków do 300 m² i lokali do 150 m². Powyżej tych progów stosuje się proporcję 8% / 23% według powierzchni. Takiej oferty program nie policzy. W Niemczech przy usługach budowlanych na rzecz innego przedsiębiorcy budowlanego stosuje się §13b UStG (bez MwSt. w dokumencie, z odpowiednią adnotacją). Program tego nie obsługuje. Obie reguły należy potwierdzić z doradcą podatkowym przed implementacją.
- **Rozwiązanie:** w silniku tryby VAT na poziomie projektu: `single`, `split_by_area` (udział powierzchni), `reverse_charge` (VAT 0 + tekst adnotacji w języku oferty); opcjonalnie stawka per sekcja. Testy jednostkowe z przykładami od księgowego.

### H-06. Brak testów frontendu, testów E2E i ciągłej integracji
- **Moduł:** `frontend/` (0 testów), brak katalogu CI.
- **Przyczyna:** testy obejmują tylko backend. Nic nie uruchamia testów automatycznie przy zmianie kodu.
- **Skutek:** regresje w UI (np. błędny parametr wysyłany do API) wychodzą dopiero u użytkownika.
- **Rozwiązanie:** CI (GitHub Actions po założeniu repozytorium): lint, typy, testy backendu na SQLite **i** PostgreSQL, `alembic upgrade` + `alembic check`, build frontendu, kilka testów E2E (Playwright: logowanie, nowy projekt z szablonu, dodanie pozycji, oferta PDF).

### H-07. Testy i rozwój tylko na SQLite, docelowo PostgreSQL
- **Moduł:** `tests/conftest.py:12` (SQLite), `tests` używają `create_all`, nie migracji.
- **Przyczyna:** nie ma żadnego testu na PostgreSQL. SQLite nie egzekwuje precyzji `NUMERIC` ani stref czasowych.
- **Dowód (potwierdzone testem):** ilość `1e15` zapisana bez błędu (na SQLite). W PostgreSQL `NUMERIC(14,4)` przekroczy zakres i zwróci błąd 500. Daty w SQLite są zapisywane bez strefy (zob. M-05).
- **Rozwiązanie:** testy w CI na obu bazach, walidacja zakresów w schematach Pydantic (np. `quantity ≤ 9 999 999 999`), testy migracji.

### H-08. Brak procedury aktualizacji, monitoringu i odtwarzania systemu
- **Moduł:** cała infrastruktura (`README.md`, `start.bat`, `docker-compose.yml` zawiera tylko bazę).
- **Przyczyna:** nie ma obrazu aplikacji, konfiguracji produkcyjnej (reverse proxy, HTTPS), logowania do pliku z rotacją, monitoringu dostępności, a `/api/health` nie sprawdza bazy.
- **Rozwiązanie:** etap 6 roadmapy: Dockerfile, compose z aplikacją, bazą i proxy (HTTPS), logi strukturalne z rotacją, health z testem bazy, monitoring zewnętrzny, opisane procedury aktualizacji i odtwarzania (DEPLOYMENT_GUIDE).

### H-09. Kwoty w SQLite zapisywane jako binarne liczby zmiennoprzecinkowe
- **Moduł:** `backend/app/models.py:30-33` (`Numeric`) w połączeniu z SQLite (`db.py`).
- **Przyczyna:** SQLite nie ma typu dziesiętnego. Kolumny `NUMERIC(14,2)` i `NUMERIC(14,4)` są fizycznie zapisywane jako `REAL` (double) albo `INTEGER`. SQLAlchemy zamienia je przy odczycie z powrotem na `Decimal` z zaokrągleniem do skali kolumny. Silnik liczy poprawnie na `Decimal`, ale **przechowywanie** kwot nie jest dziesiętne.
- **Dowód (potwierdzone):** w bazie `typeof(projects.total_net) = 'real'` (27725.08), `material_prices.purchase_price = 'real'`. Dla wartości poza zakresem (ilość 1e15) zapisano `120000000000000032` zamiast `120000000000000000`.
- **Skutek:** przy typowych kwotach (do ok. 10 cyfr) odczyt z zaokrągleniem do skali kolumny zwraca dokładną wartość, więc dziś wyniki są poprawne. Jest to jednak niezgodne z wymaganiem „żadnych float w finansach”, a migracja do PostgreSQL musi każdą wartość kwantyzować do skali kolumny i weryfikować. Zapisy wersji (JSON) przechowują kwoty jako tekst, więc są dokładne.
- **Rozwiązanie:** docelowo PostgreSQL `NUMERIC` (etap 2). W skrypcie migracji: odczyt przez SQLAlchemy jako `Decimal`, kwantyzacja do skali, porównanie sum per projekt przed i po. Do czasu migracji: walidacja zakresów (E2-05 / H-07).

---

## 4. Problemy MEDIUM

| ID | Moduł | Problem i przyczyna | Dowód | Rozwiązanie |
|---|---|---|---|---|
| M-01 | `engine/calc.py:446-455` | Pozycja z ceną stałą nie dostaje udziału w narzutach **kosztowych** (Kp, rezerwa), więc jej koszt całkowity i marża są zawyżone. | Test: Kp 50% kosztowy, pozycja koszt 100, cena 120 → marża 20, choć realny koszt z Kp to 150 (marża −30). | Narzuty kosztowe liczone także dla pozycji z ceną stałą (tylko do kosztu i marży, nie do ceny). Decyzja do potwierdzenia przez Karola. Test jednostkowy. |
| M-02 | `services/catalog.py:140-148`, `engine/calc.py:359-367` | Sprzęt w innej walucie niż projekt dostaje koszt 0 i flagę `price_missing`, ale silnik ostrzega tylko o brakujących cenach **materiałów**. | Test: sprzęt 500 EUR w projekcie PLN → koszt 0,00, lista ostrzeżeń pusta. | Przekazać `price_missing` dla sprzętu i robocizny do silnika i generować ostrzeżenie. Blokada wysłania oferty z brakami cen (z możliwością świadomego obejścia). |
| M-03 | `routers/projects.py:585-604` | `PATCH /items/{id}` z `section_id` zapisuje przeniesienie, ale odpowiedź (i zapisane sumy projektu) jest liczona ze stanu w pamięci, w którym pozycji nie ma w żadnej sekcji. `sort` nie jest przeliczany. | Test: po przeniesieniu pozycja nie występuje w odpowiedzi w żadnej sekcji, w bazie jest w nowej sekcji. | Przenosić przez kolekcje (`old.items.remove`, `new.items.append`), nadać `sort`, test API. UI dziś tej funkcji nie używa. |
| M-04 | `routers/projects.py:300-301` | Współczynniki poziomów i warunków w projekcie nie mają walidacji (biblioteka ma `gt=0, le=10`). | Test: `level_factors={"standard": -1}` → 200, roboczogodziny −0,5 h. | `dict[str, Decimal(gt=0, le=10)]`, walidacja też w silniku. |
| M-05 | `models.py:26-38`, SQLite | Na SQLite daty zapisują się bez strefy. API zwraca np. `2026-12-05T13:36:32` (UTC bez „Z”), a przeglądarka traktuje to jako czas lokalny. Historia zmian i dziennik pokazują godziny przesunięte o 1–2 h. | Test: `updated_at` bez offsetu, zapis w bazie w UTC. | Serializacja zawsze z `Z`/offsetem (`jsonable`), na SQLite przypisywać UTC przy odczycie. |
| M-06 | `exports/xlsx.py`, `routers/materials.py:356-379` | Wstrzykiwanie formuł: tekst zaczynający się od `=`, `+`, `-`, `@` trafia do Excela jako formuła. | Test: pozycja `=HYPERLINK(...)` zapisana w XLSX jako formuła. | Poprzedzać takie wartości apostrofem lub ustawiać typ komórki na tekst; to samo w CSV. |
| M-07 | wszystkie edycje projektu | Brak kontroli współbieżności: dwie osoby edytujące ten sam projekt nadpisują sobie zmiany bez ostrzeżenia. | Analiza kodu (brak wersji/ETag). | Pole `row_version` w projekcie, nagłówek `If-Match`, 409 przy konflikcie, komunikat w UI. |
| M-08 | `routers/projects.py:607-616` | Usunięcie pozycji nie tworzy wersji. Dane są tylko w dzienniku (README przyznaje: brak przycisku przywrócenia). | Analiza kodu. | Przycisk „Przywróć” w historii (odtworzenie z `item_data`) albo kosz pozycji. |
| M-09 | `routers/library.py:204-215` | „Wersjonowanie” zestawów to tylko licznik. Poprzedni skład zestawu jest tracony. | Analiza kodu. | Tabela historii zestawów (snapshot składu przy każdej zmianie) i podgląd różnic. |
| M-10 | `routers/projects.py:124-130`, `materials.py:34-50`, `offers.py:137-203` | Każda zmiana w projekcie ponownie wczytuje i przelicza cały projekt i zwraca pełny stan. Lista materiałów i eksport robią osobne zapytanie o ceny dla każdego materiału (N+1). Dashboard wczytuje wszystkie projekty do pamięci. | Pomiar: edycja pozycji 125 ms (projekt 16 pozycji), lista 200 materiałów 102 ms. Przy 500+ pozycjach i dziesiątkach tysięcy materiałów czasy wzrosną liniowo. | Zapytania zbiorcze o ceny, agregaty dashboardu w SQL, test wydajności z dużym projektem (np. 1 000 pozycji) i progiem czasu. |
| M-11 | `routers/settings.py`, `routers/auth.py:57-59` | Uprawnienia zbyt zgrubne: kosztorysant zmienia stawki robocizny i współczynniki całej firmy, usuwa szablony. Podgląd widzi listę użytkowników z e-mailami. | Test: `viewer` → `GET /auth/users` 200. | Macierz uprawnień (np. stawki i współczynniki tylko admin lub osobna rola), lista użytkowników tylko dla admina. |
| M-12 | `routers/projects.py:319-339` | Projekt zaakceptowany lub wysłany można dalej dowolnie edytować bez ostrzeżenia. | Analiza kodu. | Blokada edycji od statusu „Wysłany” z jawnym odblokowaniem (zapis w dzienniku i automatyczna wersja). |
| M-13 | `routers/projects.py:884-889`, `:966-968` | Kalkulator przewodów nalicza robociznę układania od długości **z zapasem materiałowym**. Kalkulator rozdzielnicy nalicza montaż aparatu za sztukę niezależnie od liczby modułów. | Analiza kodu. | Robocizna od długości bez zapasu. Opcja normy na moduł. Testy. |
| M-14 | `auth.py`, `routers/auth.py`, `frontend/src/api.ts` | Brak limitu prób logowania, tokeny ważne po zmianie hasła (brak unieważniania), token w `localStorage`. | Test: 30 błędnych prób bez blokady, stary token po zmianie hasła → 200. | Limit prób (np. 5/min na konto i IP), `token_version` w użytkowniku, krótszy token + odświeżanie, docelowo cookie `HttpOnly`. |
| M-15 | `main.py` | Brak konfiguracji logów (tylko stdout uvicorna), brak identyfikatora żądania, `/api/health` nie sprawdza bazy. | Analiza kodu. | Logi strukturalne z rotacją, `request_id`, health z `SELECT 1`. |
| M-16 | `routers/projects.py:277-282`, `settings.py:125-131` | Żądania GET zapisują do bazy (przeliczenie i zapis sum, tworzenie ustawień firmy). | Analiza kodu (w teście sumy się nie zmieniły, więc zapisu nie było). | Sumy zapisywać tylko przy zmianach. GET bez zapisu. |
| M-17 | `services/catalog.py:46-61` | Brak informacji o wieku ceny przy wyborze i w ofercie, brak ostrzeżenia o cenach starszych niż N dni. | Analiza kodu. | Ostrzeżenie o cenach starszych niż próg ustawiany przez firmę, kolumna „data ceny” w kosztorysie. |
| M-18 | `routers/projects.py:177-182`, `offers.py:75-79`, `models.py:464` | Numer projektu i oferty liczony jako max+1 bez blokady. Numer oferty nie jest unikalny w bazie. | Analiza kodu. | Licznik w tabeli z blokadą wiersza, `UNIQUE(number)` dla ofert. |
| M-20 | `frontend/package.json` | `react-router-dom` 6.30 ma znane podatności (npm audit: 1 high, 1 moderate – open redirect, ReDoS w dopasowaniu ścieżek, problemy SSR). Aplikacja nie używa SSR ani przekierowań z danych użytkownika, więc realne ryzyko jest niskie. Backend: `pip-audit` bez podatności. | `npm audit --omit=dev` 2026-12-05. | Aktualizacja do React Router 7 (zmiana łamiąca, ok. 0,5–1 dnia), skanowanie zależności w CI. |
| M-19 | `routers/materials.py:269-335` | Import: brak limitu rozmiaru pliku, całość w pamięci, zapytania per wiersz. Błąd bazy (inny niż `ValueError`) daje 500 zamiast raportu wiersza. | Analiza kodu. | Limit rozmiaru, przetwarzanie wsadowe, obsługa wyjątków bazy jako błąd wiersza, test z 20 000 wierszy. |

---

## 5. Problemy LOW

| ID | Moduł | Problem | Rozwiązanie |
|---|---|---|---|
| L-01 | `frontend` build | Jedna paczka JS 1,18 MB (339 kB gzip). | Lazy loading stron (`React.lazy`). |
| L-02 | `frontend/src` | 5 ostrzeżeń oxlint (`setState` w `useEffect`, brak zależności hooka). | Poprawić przy okazji zmian w tych plikach. |
| L-03 | `routers/settings.py:160-165` | `GET /settings/company/logo` bez logowania. | Dopuszczalne (logo jest publiczne w ofertach). Udokumentować lub dodać autoryzację. |
| L-04 | `engine/calc.py:537` | Czas realizacji zaokrąglany domyślnym trybem (HALF_EVEN), reszta silnika HALF_UP. | Ujednolicić na HALF_UP. |
| L-05 | `routers/projects.py:261-270` | „Nowy z projektu” kopiuje tylko narzuty i metodę, a „Duplikuj” kopiuje wszystkie ustawienia. | Ujednolicić (`V.apply_settings`). |
| L-06 | `frontend` | Potwierdzenia usuwania przez `window.confirm`. | Modale Mantine z opisem skutków. |
| L-07 | `requirements.txt` | Ostrzeżenia o przestarzałym `httpx` w `TestClient`, pakiety przypięte bez skanowania podatności. | Aktualizacje zależności w CI (`pip-audit`, `npm audit`). |
| L-08 | `README.md` vs `start.bat` | README: „SQLite tylko w testach”, a realna instalacja działa na SQLite. Domyślne hasło w `docker-compose.yml`. | Zaktualizować dokumentację (DEPLOYMENT_GUIDE). |
| L-09 | `models.py:212`, `services/catalog.py:64-72` | Stawka robocizny wiązana z normą przez nazwę zawodu (tekst), nie klucz obcy. Zmiana nazwy zawodu „gubi” stawki. | FK do `labor_trades` (z migracją danych). |
| L-10 | `exports/pdf.py:471` | Stopka oferty obcinana do 150 znaków bez ostrzeżenia. | Zawijanie lub walidacja długości w ustawieniach. |

---

## 6. Ocena obszarów

| Obszar | Ocena | Komentarz |
|---|---|---|
| Architektura | dobra dla jednej firmy | Czytelny podział: routery → serwisy → silnik/eksporty → ORM. Brak warstwy firmy (C-01). Routery projektu duże (980 linii), ale spójne. |
| Kod źródłowy | dobry | Typowanie, `Decimal`, czytelne nazwy po polsku. Kilka importów wewnątrz funkcji, brak lintera w backendzie (ruff). |
| Baza danych | dobra, bez multi-tenant | Migracja zgodna z modelami, sensowne typy liczbowe, snapshoty. Brak `company_id`, część kluczy tekstowych (L-09), brak unikalności numerów ofert. |
| Backend / API | dobry | 98 operacji, spójne błędy po polsku. Brak wersjonowania API i paginacji większości list. Kilka luk uprawnień (H-02, M-11). |
| Frontend | funkcjonalny | Wszystkie przyciski, które sprawdziłem, wywołują realne operacje. Brak testów (H-06), duża paczka (L-01), brak obsługi konfliktów edycji (M-07). |
| Silnik kalkulacyjny | bardzo dobry | Poprawny matematycznie w testowanych przypadkach. Do poprawy: narzuty kosztowe dla cen stałych (M-01), ostrzeżenia o brakach cen (M-02), VAT (H-05), walidacja współczynników (M-04). |
| Interfejs | do dopracowania | Pełny zakres funkcji, ale brak blokad edycji, brak przenoszenia pozycji, `window.confirm`, godziny w złej strefie (M-05). Wymaga testów z użytkownikami. |
| Bezpieczeństwo | wystarczające lokalnie, niewystarczające sieciowo | bcrypt, JWT, role, dziennik. Do poprawy: H-02, H-04, M-06, M-11, M-14. Szczegóły: SECURITY_REPORT.md. |
| Wydajność | wystarczająca dla MVP | Czasy odpowiedzi ~100 ms na danych demo. Ryzyka skalowania: M-10, M-19. |
| Funkcjonalności | zgodne z README | Zrealizowany zakres opisany w README się potwierdza. Braki: zob. §7. |

---

## 7. Brakujące funkcjonalności (wobec kryteriów gotowości produktu)

| Kryterium | Stan | Braki |
|---|---|---|
| Poprawny silnik kosztorysowy | w większości | VAT mieszany i §13b (H-05), narzuty kosztowe dla cen stałych (M-01), ostrzeżenia o brakach cen (M-02) |
| Stabilna baza danych | częściowo | aktualizacje (C-03), testy na PostgreSQL (H-07) |
| Pełna obsługa projektów | w większości | przenoszenie i sortowanie pozycji w UI, blokada po wysłaniu (M-12), przywracanie usuniętej pozycji (M-08), rozliczenie powykonawcze |
| Działający generator ofert | tak, z zastrzeżeniem | archiwizacja wysłanego PDF (H-01), edytor szablonu oferty, wysyłka e-mail |
| Historia zmian | tak | poprawne strefy czasowe (M-05), historia zestawów (M-09) |
| Zarządzanie użytkownikami | podstawowe | reset hasła przez e-mail, wymuszenie zmiany hasła, limit logowań, macierz uprawnień |
| Izolacja danych firm | **nie** | C-01 |
| Bezpieczeństwo | częściowo | SECURITY_REPORT.md |
| Automatyczne testy | backend tak, frontend nie | H-06, H-07 |
| Monitoring | **nie** | H-08, M-15 |
| Kopie zapasowe | **nie** (brak odtwarzania) | C-02 |
| Dokumentacja | częściowa | uzupełniona w tym etapie (dokumenty w `docs/`) |
| Wdrażanie nowych klientów | **nie** | kreator pierwszej konfiguracji, import cenników i stawek, firma testowa |
| Procedura aktualizacji | **nie** | C-03 |
| Procedura odtwarzania | **nie** | C-02, H-08 |

Poza kryteriami (z README „Co zostało”): przedmiar z PDF, integracje z hurtowniami, GAEB/Datanorm, raporty per piętro i pomieszczenie, moduł AI. To funkcje na etap po pilotażu.

---

## 8. Ryzyka techniczne

1. **Utrata danych** w instalacji lokalnej (C-02, C-03). Prawdopodobieństwo średnie, skutek krytyczny. Działanie: zrobić w etapie 1, zanim Karol wprowadzi prawdziwe projekty.
2. **Przebudowa pod wiele firm** (C-01) dotyka każdej tabeli i każdego zapytania. Im później, tym drożej. Działanie: decyzja o modelu wdrożenia przed dalszą rozbudową bibliotek.
3. **Rozbieżność SQLite / PostgreSQL** (H-07). Błędy ujawnią się dopiero przy pierwszym wdrożeniu serwerowym.
4. **Odpowiedzialność za treść oferty i VAT** (H-01, H-05). Błędna stawka lub zmieniona oferta to ryzyko finansowe klienta.
5. **Wersje zależności:** projekt używa bardzo świeżych wersji (React 19, TypeScript 7, Vite 8, FastAPI 0.165). Bez CI i skanowania aktualizacje mogą psuć build.
6. **Brak repozytorium Git:** kod istnieje tylko jako archiwum. Nie ma historii zmian ani możliwości przeglądu. Działanie: założyć prywatne repozytorium (Karol zatwierdził, trzeba podłączyć GitHub).

---

## 9. Dowody i odtwarzalność

- Testy jednostkowe i API: `cd backend && python -m pytest -q` → 34 passed (TESTING_REPORT.md).
- Testy celowane: `docs/audit/probe.py` (uruchamiany na instancji z bazą tymczasową, wyniki w TESTING_REPORT.md §3).
- Migracje: `alembic upgrade head` + `alembic check` na pustej bazie SQLite.
- Frontend: `npm ci && npm run build`, `npx oxlint`.
