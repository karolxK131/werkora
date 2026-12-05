# Plan etapu 3 – wiele firm w jednej aplikacji (multi-tenancy)

Stan: **plan zaakceptowany 2026-12-05 (Q-1, Q-2, Q-3 wg rekomendacji); część 3a wykonana – raport cząstkowy
w IMPLEMENTATION_STATUS.md.** Zmiana względem planu: `tenant_id NOT NULL` i unikalności per firma weszły
już do 3a (bez nich nie da się założyć drugiej firmy z własną biblioteką – E3-05); w 3b zostają RLS,
role bazy, generowane testy izolacji i dokumentacja.
Gałąź robocza: `etap-3` (od `main` = 0.3.0). Podstawa: TARGET_ARCHITECTURE §2, MIGRATION_PLAN §3,
ADR-003/004/007, decyzje D-03, D-05, D-06 (a), D-07 (b).

## 1. Cel

Jedna instalacja obsługuje wiele firm. Dane każdej firmy (projekty, klienci, biblioteka, ceny, oferty,
ustawienia) są niewidoczne dla innych firm na dwóch niezależnych poziomach: w kodzie aplikacji
(filtr firmy w każdym zapytaniu) i w bazie (PostgreSQL Row-Level Security). Konto użytkownika może
należeć do kilku firm, z inną rolą w każdej.

## 2. Zakres i poza zakresem

| W etapie 3 | Poza etapem 3 |
|---|---|
| Tabele `tenants`, `tenant_members`; `tenant_id` we wszystkich tabelach danych | zaproszenia e-mail, reset hasła, sesje w cookie (etap 4) |
| Wybór aktywnej firmy po zalogowaniu i przełączanie firm | pełne uprawnienia roli Employee (etap 4, spec. gotowa) |
| Filtr firmy w każdym zapytaniu, 404 dla zasobu innej firmy | rejestracja firm z zewnątrz, płatności (etap 4/8) |
| RLS + FORCE, rola bazy aplikacji bez BYPASSRLS | S3, archiwum PDF (etap 5) |
| Biblioteka startowa nowej firmy (D-06 a) | synchronizacja ze wspólnym katalogiem (później, W-2) |
| Generowane testy izolacji: 2 firmy × wszystkie trasy | zmiany algorytmów kalkulacji |

## 3. Dwa punkty kontrolne (żeby nie oddawać jednego dużego pakietu)

**3a – model firm w aplikacji** (E3-01, E3-02, E3-03, E3-05): schemat, firma nr 1 z danych testowych,
kontekst firmy w każdym żądaniu, biblioteka startowa. Raport cząstkowy i Twoja akceptacja.

**3b – izolacja w bazie** (E3-04, E3-06, E3-07): NOT NULL, unikalności per firma, RLS, role bazy,
generowane testy izolacji, dokumentacja. Raport etapu i akceptacja przed scaleniem.

## 4. Zadania

| ID | Zadanie | Kryterium ukończenia | Test |
|---|---|---|---|
| E3-01 | Migracja A (tylko dodaje): `tenants` (UUID), `tenant_members` (użytkownik, firma, rola owner/admin/estimator/employee, status), `tenant_id` nullable we wszystkich tabelach danych | upgrade bez utraty danych na obu bazach | test migracji, baza 0.1.0 |
| E3-02 | Firma nr 1 z istniejących danych: nazwa z ustawień firmy, członkostwa z obecnych kont (admin → owner dla pierwszego administratora, admin → admin, estimator → estimator, viewer → employee), uzupełnienie `tenant_id`; idempotentne | 0 wierszy bez firmy, wyniki silnika identyczne (testy złote, referencyjne, raport) | test + raport |
| E3-03 | Kontekst firmy: po zalogowaniu aktywna firma w tokenie (`tid`) sprawdzana z członkostwem przy każdym żądaniu; `POST /api/session/tenant` do przełączania; jedno miejsce z filtrem firmy dla zapytań; w PostgreSQL `SET LOCAL app.tenant_id` | każde zapytanie o dane w kontekście firmy; zasób innej firmy = 404 | testy API |
| E3-05 | Biblioteka startowa nowej firmy (D-06 a): kopia bez cen, z odnośnikiem `catalog_ref` do źródła (pod przyszłą synchronizację) | nowa firma ma własną, niezależną bibliotekę; zmiana w jednej firmie nie zmienia drugiej | testy API + izolacja |
| E3-04 | Migracja B (zawęża): `tenant_id NOT NULL`, unikalności złożone (np. numer projektu, kod materiału per firma), polityki RLS + FORCE, role bazy `wyceny_owner` (migracje) i `wyceny_app` (aplikacja, bez BYPASSRLS) | aplikacja działa na roli bez BYPASSRLS; zapytanie bez kontekstu firmy = 0 wierszy | testy PostgreSQL |
| E3-06 | Generowane testy izolacji: 2 firmy × wszystkie trasy API × odczyt / zmiana / usunięcie, plus eksporty XLSX i PDF | 0 przecieków; nowa trasa bez testu izolacji = błąd CI | CI na obu bazach |
| E3-07 | Dokumentacja modelu firm i autoryzacji, aktualizacja raportów | dokumenty zgodne z kodem | przegląd |

Nakład (roadmapa): 13,5–20,5 osobodnia – największy etap do tej pory.

## 5. Ważne skutki

- **Instalacja na Windows (SQLite)** po aktualizacji automatycznie dostaje „firmę nr 1” z obecnych
  danych (inaczej przestałaby działać). Kopia bazy przed migracją jak zawsze. RLS istnieje tylko
  w PostgreSQL – w SQLite izolację zapewnia filtr aplikacji, ale lokalnie i tak jest jedna firma.
- **Produkcja (D-07 b)** dalej startuje pusta: firma nr 1 z danych dotyczy tylko instalacji testowych
  i lokalnej. Na produkcji firmy powstają przez rejestrację (etap 4).
- **Logowanie**: po wdrożeniu użytkownik należący do kilku firm wybiera firmę po zalogowaniu.
  Przy jednej firmie – bez zmian.
- Zmienia się dużo zapytań (ok. 50 w trasach API). Ochrona: testy złote, referencyjne, istniejące
  testy API na obu bazach oraz generowane testy izolacji.

## 6. Decyzje do potwierdzenia

| Nr | Pytanie | Rekomendacja |
|---|---|---|
| Q-1 | Identyfikatory w API (ADR-004) | **zostają liczby całkowite**, izolacja przez filtr firmy + RLS (zasób innej firmy = 404); UUID tylko dla firm i przyszłych linków do dokumentów. Mniejsza migracja, wersje JSON bez zmian. |
| Q-2 | Zawartość biblioteki startowej nowej firmy (D-06 a) | **struktura bez cen i bez danych DEMO jako „prawdziwych”**: kategorie materiałów, rodzaje prac (bez stawek), współczynniki trudności, zestawy narzutów; zestawy montażowe i normy czasu tylko jako opcja „wczytaj przykładowe (oznaczone DEMO, do weryfikacji)”. Zgodne z D-07: firma nie startuje z danych demo, chyba że świadomie je wczyta. |
| Q-3 | Czy dzielimy etap na 3a i 3b z raportem cząstkowym | **tak** – mniejsze pakiety do sprawdzenia. |

## 7. Kryteria akceptacji etapu 3

1. Wszystkie dotychczasowe testy zielone na SQLite i PostgreSQL; testy złote i referencyjne co do grosza.
2. Generowane testy izolacji: 0 przecieków między dwiema firmami na wszystkich trasach i eksportach.
3. Na PostgreSQL aplikacja działa na roli bez BYPASSRLS; zapytanie bez kontekstu firmy zwraca 0 wierszy.
4. Aktualizacja bazy 0.1.0 / 0.3.0 (SQLite) daje firmę nr 1 bez utraty danych; raport zgodności.
5. Konto w dwóch firmach widzi tylko dane aktywnej firmy i może się przełączać.
6. Raport etapu (7 punktów) i Twoja akceptacja przed scaleniem i etapem 4.

## 8. Ryzyka

| Ryzyko | Zabezpieczenie |
|---|---|
| przeoczone zapytanie bez filtra firmy | jedno miejsce filtrowania + RLS jako druga warstwa + test generowany po wszystkich trasach |
| zmiana wyników kalkulacji | testy złote i referencyjne, przeliczenie projektów przed/po migracji |
| utrata danych przy migracji lokalnej | kopia przed migracją, migracja A tylko dodaje, B dopiero po weryfikacji |
| konflikt unikalności (np. ten sam kod materiału w dwóch firmach) | unikalności złożone (firma + kod) w migracji B |
| aplikacja z uprawnieniami właściciela omija RLS | osobna rola `wyceny_app` bez BYPASSRLS, test w CI |

## 9. Wycofanie

Migracja A tylko dodaje (downgrade usuwa nowe kolumny i tabele). Migracja B ma downgrade; dla bazy
lokalnej zawsze kopia przed migracją. Kod: `git revert` scalenia `etap-3`.
