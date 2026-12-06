# IMPLEMENTATION_STATUS – stan realizacji

Aktualizowany po każdym etapie. Ostatnia aktualizacja: **2026-12-06 16:30** (etap 7a zaakceptowana i scalona jako 0.9.0; 7b, 6b i 4b odłożone).

## Stan etapów

| Etap | Status | Uwagi |
|---|---|---|
| 0. Audyt techniczny | **zakończony**, decyzje D-01…D-14 udzielone | dokumenty w `docs/` |
| 1. Stabilizacja MVP | **zakończony i zaakceptowany 2026-12-05** (test paczki na Windows OK; bez GitHub Pro – ręczna dyscyplina `main`) | scalony do `main` jako 0.2.0; E1-10b (kosztorysy rzeczywiste) otwarte |
| 2. SQLite → PostgreSQL | **zakończony i zaakceptowany 2026-12-05** (PostgreSQL 18) | scalony do `main` jako 0.3.0; E2-05 dla bazy Karola – gdy prześle plik |
| 3. Multi-tenancy | **zakończony i zaakceptowany 2026-12-05** | scalony do `main` jako 0.4.0 (PR #3) |
| 4. System użytkowników | plan zaakceptowany z U-1…U-6; **4a zaakceptowana 2026-12-05, scalona do `main` jako 0.5.0**; 4b odłożony decyzją Karola (wrócimy po domenie i DNS dla EmailLabs) | gałąź `etap-4` |
| 5. Historia i niezmienność | plan zaakceptowany z H-1…H-6; **5a zaakceptowana 2026-12-05, scalona do `main` jako 0.6.0**; **5b zaakceptowana 2026-12-06 (blokada we wszystkich statusach po wysłaniu), scalona do `main` jako 0.7.0** | gałąź `etap-5`; E5-06 (VAT) czeka na księgowego |
| 6. Infrastruktura produkcyjna | plan zaakceptowany 2026-12-06 z I-1…I-6; **6a zaakceptowana 2026-12-06 08:51, scalona do `main` jako 0.8.0**; 6b odłożony decyzją Karola (2026-12-06 09:27) do czasu kont i domeny | gałąź `etap-6` |
| 7. Bezpieczeństwo i RODO | plan zaakceptowany 2026-12-06 09:35 z J-1…J-7; **7a zaakceptowana 2026-12-06 17:34, scalona do `main` jako 0.9.0**; 7b czeka na staging (6b), prawnika i decyzję o teście penetracyjnym | gałąź `etap-7` |
| 8. Płatności i administracja SaaS | nie rozpoczęty | |

## Raport cząstkowy etapu 7a (2026-12-06 16:30) – zaakceptowany 17:34, scalony jako 0.9.0

**Zrobione:** E7-01 przegląd ASVS 5.0 L1–L2 (253 wymagania, SECURITY_ASVS.md) z poprawkami; E7-02 limity zapytań,
rozmiaru i importu; E7-03 nagłówki, `/docs` wyłączone w produkcji; E7-04 dziennik z IP i przeglądarką, eksport
i anonimizacja klienta, eksport i usunięcie firmy (30 dni karencji + polecenie operatora), usunięcie konta,
retencja; E7-05 projekty dokumentów dla prawnika (docs/legal/); E7-06a OWASP ZAP w CI; E7-07 TOTP obowiązkowe dla
Właściciela i Administratora, kody zapasowe, lista sesji.

**Błędy znalezione i poprawione:** krytyczny – odczyt dowolnego pliku serwera przez `/..%2f..%2f…` (od 0.1.0,
także Windows); hasła > 72 bajtów → 500; brak ochrony XML w imporcie XLSX; błędy 500 na nietypowych danych
(znalezione skanem ZAP); lista popularnych haseł 54 pozycje; logo bez sprawdzenia treści.

**Testy:** SQLite 812/28, PostgreSQL 823/17, PostgreSQL+RLS+S3 825/15, Vitest 23, wdrożenie e2e z TOTP i PITR, ZAP
(TESTING_REPORT §13).

**Uwaga przy aktualizacji:** Właściciel i Administrator muszą przy pierwszym logowaniu skonfigurować aplikację
uwierzytelniającą (lokalnie można wyłączyć `MFA_ENFORCE=0`). Sesja wygasa po 2 h bezczynności.

**Otwarte (częściowe, opisane w SECURITY_ASVS.md):** baza wycieków haseł (usługa zewnętrzna – decyzja), MFA dla
pozostałych ról (decyzja firmy), audit_log modyfikowalny przez rolę aplikacji, logi poza serwerem, SBOM, terminy
aktualizacji zależności. 7b: staging + TLS + pełny ZAP, pentest zewnętrzny, dokumenty po prawniku.

## Raport cząstkowy etapu 6a (2026-12-06 05:00) – zaakceptowany 08:51

**1. Co zrobiono (bez kont dostawców):**
- **E6-01 Docker:** obraz aplikacji (frontend zbudowany w obrazie, użytkownik bez root, ok. 380 MB) i obraz
  PostgreSQL 18 z WAL-G 3.0.10 (suma kontrolna sprawdzana przy budowie). `deploy/compose.prod.yml`: Caddy
  (HTTPS Let's Encrypt, HSTS, nagłówki bezpieczeństwa, limit 25 MB), aplikacja, baza, kopie, strażnik kopii,
  zadania migracji i odtworzenia. Konfiguracja tylko przez `.env` na serwerze (wzór bez sekretów); aplikacja
  nie dostaje hasła właściciela schematu.
- **E6-03a PITR:** archiwizacja WAL co ≤ 60 s, dzienna kopia pełna, retencja 14, szyfrowanie kopii (klucz
  tylko u Ciebie i na serwerze), baza bez skonfigurowanej archiwizacji odmawia startu. Odtworzenie do punktu
  w czasie wyłącznie do pustego katalogu (nie nadpisze żywej bazy). Kopia plików ofert do drugiego magazynu
  bez nadpisywania. Procedura: BACKUP_AND_RECOVERY §4.
- **E6-04a:** `/api/ready` (baza, schemat, magazyn), logi JSON z identyfikatorem żądania i bez parametrów
  zapytań, Sentry włączane `SENTRY_DSN` – przed wysłaniem usuwane dane osobowe, treść żądań, SQL i zmienne.
  Strażnik kopii alarmuje (sygnał „żyję” do zewnętrznego monitora), gdy WAL opóźnia się > 5 min albo kopia
  pełna ma > 26 h.
- **E6-05a:** `deploy/deploy.sh` – kopia przed migracją → migracja → nowa wersja → test gotowości i dymny →
  przy błędzie automatyczny powrót. CI: job `deploy-e2e` (pełne wdrożenie, PITR, aktualizacja, wycofanie
  zepsutego obrazu) i publikacja obrazów w prywatnym GHCR z `main`.

**2. Testy:** SQLite 695/27 pominiętych, PostgreSQL 706/16, PostgreSQL+RLS+S3 707/15, frontend 23;
wdrożenie end-to-end zielone lokalnie i w CI (commit `bf6c363`, wszystkie joby zielone). Odtworzenie do
punktu w czasie: ok. 20 s na danych testowych, dane sprzed punktu kompletne, PDF identyczny co do bajtu.
Silnik obliczeń i testy złote bez zmian (M-01 nietknięty).

**3. Odstępstwa od planu:** Caddy sprawdza `/api/health` (proces i baza), a `/api/ready` (także magazyn)
sprawdza skrypt wdrożenia – żeby chwilowa niedostępność magazynu nie odcinała całej aplikacji. Próg alarmu
WAL 5 min (plan: alarm przed przekroczeniem RPO 15 min). Kryterium „błąd testowy trafia do Sentry” jest
sprawdzone filtrem w testach; wysyłka do prawdziwego Sentry UE – w 6b po założeniu organizacji.

**4. Co zostaje (6b, potrzebne od Ciebie):** konto OVHcloud (VPS w Polsce) i Hetzner (magazyn kopii),
domena z dostępem do DNS, organizacja Sentry w regionie UE, adres/telefon do alertów. Potem: utwardzenie
serwera i ocena TLS A (E6-02), staging (E6-05b), ćwiczenie odtworzenia na nowym serwerze z pomiarem RTO
(E6-03b), alerty (E6-04b), procedury (E6-06). Bez zmian: E5-06 (VAT), 4b, E1-10b, E2-05.

## Raport z etapu 5 (2026-12-06 00:50) – część 5b, zaakceptowana 00:52

**1. Co zrobiono (5b):**
- **E5-03 Zatwierdzanie i blokada:** wersja ma status robocza/zatwierdzona; wystawienie oferty zatwierdza jej
  wersję. Projekt po wysłaniu oferty jest zablokowany: każda trasa zmieniająca pozycje, ilości, ceny, narzuty
  i dane projektu zwraca 409. Odblokowanie tylko „Wróć do wyceny” z powodem (3–500 znaków) zapisanym
  w historii projektu; wysłana oferta i zatwierdzona wersja zostają nietknięte. Dwie warstwy: aplikacja
  (sprawdzenie przed zapisem) i baza (wyzwalacze na SQLite i PostgreSQL – zapytanie SQL z pominięciem
  aplikacji też nie przejdzie).
- **E5-04 Historia zestawów:** każda zmiana zestawu zostawia poprzedni skład (materiały, robocizna, sprzęt)
  do wglądu; zapisana wersja jest niezmienna (aplikacja + baza). Widok „Historia składu” w karcie zestawu.
- **E5-07 Historia ustawień:** każda zmiana stawek robocizny, współczynników trudności i ustawień firmy
  (narzuty domyślne, warunki, dane na ofercie, logo jako odcisk SHA-256) zapisuje w tej samej transakcji:
  co, było → jest, kto, kiedy. Zakładka „Ustawienia → Historia zmian” (tylko role z kosztami). Historii nie
  da się zmienić ani usunąć.
- **E5-05 Testy niezmienności:** po wysłaniu oferty test zmienia ceny materiałów, stawki, współczynniki,
  narzuty domyślne, warunki, dane i logo firmy, skład zestawu, a potem podmienia silnik na „zepsuty”.
  Zatwierdzona wersja (dane i sumy), sumy projektu i pobrany PDF – bez zmian co do grosza i bajtu;
  rozjazd przeliczenia jest pokazany (`recalculation_differs`), nie ukryty. „Wróć do wyceny” + przywrócenie
  zatwierdzonej wersji odtwarza dokładnie sumy wystawionej oferty.
- **E5-08 Interfejs:** znacznik „Zablokowany – oferta wysłana”, baner z przyciskiem „Wróć do wyceny”
  (okno z powodem), pola edycji wyłączone, statusy „przed wysłaniem” niedostępne z zablokowanego projektu;
  w Wersjach znacznik zatwierdzona/robocza i przycisk „Zatwierdź”; historia zestawu i ustawień.

**2. Naprawione przy okazji:** funkcja wyzwalacza z poprzedniego commita czytała kolumnę `status`, której
nie ma w tabeli dokumentów – w PostgreSQL blokada działała, ale z mylącym błędem; teraz funkcja nie czyta
kolumn, a test sprawdza dokładny komunikat. Na PostgreSQL bez RLS (schemat z `create_all`) znak `%`
w treści wyzwalacza psuł tworzenie schematu w testach – poprawione.

**3. Testy:** SQLite 684/27 pominiętych, PostgreSQL 695/16, PostgreSQL+RLS z magazynem S3 696/15;
frontend 23 (Vitest) + test w przeglądarce (blokada, „Wróć do wyceny”, wersje, historie). Silnik obliczeń,
testy złote i referencyjne bez zmian (M-01 nietknięty).

**4. Interpretacja do potwierdzenia:** H-3 mówiło o blokadzie w statusach „wysłana” i „zaakceptowana”.
Zablokowałem wszystkie statusy po wysłaniu oferty: wysłany, oczekuje na odpowiedź, zaakceptowany,
w realizacji, zakończony (w każdym z nich klient ma już ofertę). „Odrzucony”, „zarchiwizowany” i statusy
przed wysłaniem – bez blokady. Zmiana statusu między statusami zablokowanymi (np. wysłany → zaakceptowany)
jest dozwolona; przeniesienie do kosza też.

**5. Zmiany odczuwalne:** po aktualizacji projekty z wysłaną ofertą będą zablokowane (wersje, z których
wystawiono oferty, są oznaczone jako zatwierdzone przez migrację). Historia zestawów i ustawień zaczyna się
od aktualizacji – wcześniejsze zmiany są tylko w dzienniku zdarzeń. Stawki VAT są wspólne dla rynku i nie da
się ich zmienić z aplikacji, więc nie ma ich w historii (E5-06 czeka na księgowego).

**6. Migracje (tylko dodają):** `d7f4a5b6c8e9` (status wersji + wyzwalacze), `e8a5b6c7d9f0` (historia
zestawów), `f9b6c7d8e0a1` (historia ustawień). Nowe tabele firmy mają RLS + FORCE.

**7. Co zostaje:** E5-06 (VAT 8/23 na pozycji) – czeka na księgowego (D-11). 4b – po domenie i DNS.
Uwaga na etap 7 (RODO): usunięcie danych firmy będzie musiało świadomie obejść wyzwalacze niezmienności
(osobna procedura operatora z wpisem w dzienniku) – dziś nie da się tych danych usunąć z aplikacji ani SQL.

## Raport cząstkowy etapu 5a (2026-12-05 23:00)

**1. Co zrobiono:** magazyn dokumentów (dysk lokalny na Windows, magazyn zgodny z S3 na serwerze);
każda oferta zapisywana przy wystawieniu – ponowne pobranie zwraca ten sam plik bajt w bajt (SHA-256
widoczny na liście ofert); wersja z rozbiciem kosztów jako osobny dokument tylko dla ról z kosztami;
kopia zapasowa obejmuje pliki ofert; polecenie `python -m app.documents check`.

**2. Naprawione:** ponowne pobranie oferty generowało PDF od nowa – z bieżącymi danymi firmy i logo
(H-01), z dzisiejszymi cenami wariantów i bez opcji wybranych przy wystawieniu (np. rozbicia).

**3. Testy:** SQLite 644/26, PostgreSQL 655/15, PostgreSQL+RLS z magazynem S3 – CI zielone we wszystkich wariantach; frontend 19.
Test zmienia dane firmy, logo, stawki, ceny, ilości i wariant oraz „psuje” silnik i generator PDF – pobrana
oferta jest identyczna. Silnik, testy złote i referencyjne bez zmian.

**4. Zmiany odczuwalne:** oferty wystawione przed aktualizacją nie mają oryginału – przy pierwszym pobraniu
są odtwarzane raz i oznaczane na każdej stronie „nie jest oryginałem”. Nowy katalog `backend\documents`
(objęty kopią). Inny wybór opcji przy pobraniu starej oferty = komunikat „wystaw nową ofertę”.

**5. Odstępstwo od planu:** w dev/CI zamiast MinIO – SeaweedFS (MinIO Community przestał publikować
obrazy); kod używa standardowego API S3, dostawcę produkcyjnego wybieramy w etapie 6.

**6. Co zostaje (5b):** zatwierdzanie wersji i blokada po wysłaniu, historia zestawów, historia zmian
ustawień, testy niezmienności, interfejs.

## Raport cząstkowy etapu 4a (2026-12-05 22:00)

**1. Co zrobiono:** uprawnienia ról w jednym miejscu; rola Pracownik (employee) z domyślną odmową tras
i listą dozwolonych pól (bez cen zakupu, kosztów, stawek, narzutów, marż – blokuje serwer); sesje po
stronie serwera w cookie HttpOnly z CSRF, wylogowanie na serwerze i „Wyloguj wszędzie”; limit prób
logowania (5/min konto, 20/min IP); hasła min. 12 znaków bez popularnych; członkowie firmy – odebranie
dostępu, przekazanie firmy, ochrona właściciela; `python -m app.passwords`; interfejs dla tych funkcji
i podgląd projektu dla Pracownika.

**2. Znalezione i naprawione:** `/api/assemblies` pokazywał roli podglądu koszt jednostkowy sprzętu;
3 ekrany przestawały działać dla Pracownika po odcięciu pól kosztowych; duplikat nazwy dawał błąd 500
(teraz 409); eksport JSON zawierałby tabele sesji – wyłączone.

**3. Testy:** SQLite 633/25, PostgreSQL 646/12, PostgreSQL+RLS 647/11, frontend 18; macierz trasa × rola
374 przypadki; test w przeglądarce jako Pracownik i właściciel. Silnik, testy złote i referencyjne bez zmian
(M-01 nietknięty).

**4. Zmiany odczuwalne po aktualizacji:** wszyscy logują się ponownie; konta „Podgląd” stają się
Pracownikami bez kosztów (kto potrzebuje kosztów – rola Kosztorysant); hasło ustawiane po aktualizacji
musi mieć 12 znaków.

**5. Co zostaje:** 4b – rejestracja (za flagą `REGISTRATION_OPEN`), zaproszenia, reset hasła e-mailem,
moduł e-mail (EmailLabs, Mailpit w dev), E2E w przeglądarce; wymaga domeny i rekordów SPF/DKIM/DMARC.
Poza etapem: E1-10b, E2-05 dla Twojej bazy, tagi v0.2.0–v0.4.0.

## Raport z etapu 3 (2026-12-05 21:15)

**1. Co zrobiono w 3b:** w PostgreSQL każda tabela firmy (21 + dziennik) ma Row-Level Security z FORCE –
baza sama wpuszcza tylko wiersze aktywnej firmy, przekazywanej w każdej transakcji. Aplikacja łączy się
osobną rolą `wyceny_app` bez prawa omijania RLS, migracje – rolą właściciela (`MIGRATION_DATABASE_URL`).
Skrypt `python -m app.db_roles` tworzy rolę i sprawdza izolację; aplikacja w produkcji nie wystartuje na
roli omijającej RLS ani przy tabeli bez RLS. Dokument `TENANCY_AND_AUTH.md`.

**2. Znalezione i naprawione problemy (dzięki generowanym testom):**
- eksport JSON „kopia danych” w panelu administratora zwracał dane **wszystkich firm** i listę wszystkich
  kont (bez haseł) – teraz tylko aktywna firma i jej członkowie;
- można było zapisać w swoim projekcie klienta innej firmy, w materiale kategorię innej firmy, jako
  osobę odpowiedzialną konto spoza firmy – teraz 404;
- historia projektu i użycie zestawu innej firmy zwracały pustą listę zamiast 404; identyfikatory spoza
  projektu były po cichu pomijane – teraz 404;
- zapytania omijające filtr firmy (Core) są blokowane w kodzie.
Żaden z tych przypadków nie dotyczył Twojej instalacji lokalnej (jedna firma).

**3. Zabezpieczenia – dwie niezależne warstwy:** filtr firmy w aplikacji (SQLite i PostgreSQL) oraz RLS
w PostgreSQL. Test wyłącza filtr aplikacji i sprawdza wszystkie trasy GET – sam RLS nadal nie wydaje
danych innej firmy. Zapytanie bez firmy = 0 wierszy. Ustawienie firmy jest lokalne dla transakcji
(połączenie z puli nie pamięta poprzedniej firmy).

**4. Testy:** SQLite 238 passed / 24 skipped; PostgreSQL 18: 251 / 11; PostgreSQL 18 + RLS rolą
aplikacji: 251 / 11 (CI: 252 / 11 + `db_roles check` OK). Nowe: `test_rls.py` (10),
`test_isolation_routes.py` (88 przypadków z listy tras OpenAPI – nowa trasa bez opisu w teście = błąd CI).
Testy mutacyjne potwierdzają, że testy łapią błędy. Testy złote i 13 referencyjnych bez zmian (silnik
i algorytm M-01 nietknięte).

**5. Kryteria akceptacji etapu 3 (STAGE_3_PLAN §7):** 1 ✓ (wszystkie testy na obu bazach, złote
i referencyjne co do grosza); 2 ✓ (0 przecieków po poprawkach z pkt 2); 3 ✓ (rola bez BYPASSRLS, brak
firmy = 0 wierszy); 4 ✓ (baza 0.1.0 → firma nr 1 bez utraty danych, test i raport z 3a); 5 ✓ (konto w
dwóch firmach, przełączanie); 6 – ten raport i Twoja decyzja.

**6. Zachowanie u Ciebie (Windows, SQLite):** nowa migracja RLS na SQLite nic nie zmienia; po aktualizacji
działa jak w 3a („firma nr 1”, wygląd bez zmian). Eksport JSON w panelu ma nowy format
(`wyceny-backup-2`, tylko Twoja firma). Paczkę aktualizacji dla Windows mogę przygotować do testu przed
scaleniem.

**7. Co zostaje / czy można scalić:** otwarte poza etapem: E1-10b (Twoje kosztorysy), E2-05 dla Twojej
bazy (czeka na plik), tagi v0.2.0/v0.3.0. Etap 3 można scalić do `main` jako 0.4.0 po Twojej akceptacji;
etap 4 (użytkownicy, rejestracja, Employee bez kosztów) – dopiero po niej.

## Raport cząstkowy etapu 3a (2026-12-05 20:40)

**1. Co zrobiono:** tabele `tenants` i `tenant_members`; `tenant_id` we wszystkich 21 tabelach danych
(+ dziennik); unikalności per firma (kod materiału, numer projektu, oferty itd.); „firma nr 1” z istniejących
danych w migracji (pusta baza produkcyjna – bez firmy, D-07 b); filtr firmy w jednym miejscu
(`app/tenancy.py`) dla każdego zapytania; aktywna firma w tokenie, sprawdzana z członkostwem przy każdym
żądaniu; przełączanie firm (`POST /api/session/tenant`, wybór w nagłówku przy ≥ 2 firmach); użytkownicy
per firma; biblioteka startowa bez cen i bez przykładów (DEMO tylko na życzenie, `catalog_ref`);
narzędzie operatora `python -m app.tenants`.

**2. Zmiana względem planu:** NOT NULL i unikalności per firma weszły do 3a (bez nich druga firma nie
mogłaby mieć własnej biblioteki). W 3b zostają RLS, role bazy, generowane testy wszystkich tras.

**3. Zabezpieczenia:** zapytanie o dane firmy bez wybranej firmy kończy się błędem (nie zwraca danych
wszystkich firm); zapis obiektu innej firmy = błąd; zasób innej firmy = 404; odebranie członkostwa działa
od następnego żądania; administrator firmy B nie zresetuje hasła konta, które należy też do firmy A;
logo firmy wymaga logowania (wcześniej było publiczne).

**4. Testy:** SQLite 154 passed / 11 skipped, PostgreSQL 18: 157 passed / 8 skipped; frontend 9/9;
nowe: `test_tenancy.py` (7 – izolacja, przełączanie, odebranie dostępu, biblioteka startowa, te same kody
w dwóch firmach), migracja na danych (PostgreSQL), downgrade z danymi (SQLite); testy złote i 13
referencyjnych bez zmian; projekt DEMO po świeżej instalacji: netto 27 725,08 zł jak w 0.1.0; kopia
SQLite → PostgreSQL bazy 0.1.0 po migracji firm: ZGODNE.

**5. Zachowanie u Ciebie (Windows):** po aktualizacji baza dostaje „firmę nr 1” z nazwą z ustawień firmy,
konto administratora zostaje jej właścicielem; kopia bazy przed migracją jak zawsze; wygląd bez zmian
(wybór firmy pojawia się dopiero przy dwóch firmach).

**6. Co zostaje (3b):** RLS + FORCE w PostgreSQL, rola bazy aplikacji bez BYPASSRLS, `SET LOCAL
app.tenant_id`, generowane testy izolacji wszystkich tras i eksportów, dokumentacja modelu firm.

**7. Czy można przejść do 3b:** tak, po Twojej akceptacji.

## Raport z etapu 2 (2026-12-05 17:10)

**1. Co zrobiono:** PostgreSQL 18 w CI i dla programisty (Docker); rewizja schematu `e2a1b3c4d5f6`
(JSONB w 14 kolumnach, 15 ograniczeń CHECK zgodnych z walidacją API, unikalny numer oferty, 9 indeksów
trigramowych do wyszukiwania); skrypt kopii SQLite → PostgreSQL z weryfikacją (tylko dev/staging);
raport zgodności bazy 0.1.0.

**2. Znalezione i naprawione błędy:** (a) równoległe zapisy wersji projektu lub zakładanie projektów
dawały na PostgreSQL ten sam numer → błąd 500; naprawione blokadą wiersza (test równoległy: bez blokady
pada 3/3, z blokadą przechodzi); (b) wyszukiwanie w SQLite nie łączyło „Ł” z „ł” (lower() tylko ASCII) –
naprawione, zachowanie jak w PostgreSQL.

**3. Zmienione pliki:** `app/models.py`, `migrations/versions/e2a1b3c4d5f6_*.py`, `migrations/env.py`,
`app/db.py`, `app/services/versions.py`, `app/routers/projects.py`, nowy `app/migrate_sqlite_to_pg.py`,
`.github/workflows/ci.yml`, `docker-compose.dev.yml`, testy: `test_postgres.py`, `test_database_parity.py`,
`test_pg_transfer.py`, `conftest.py`, `test_backup.py`.

**4. Testy:** SQLite 146 passed / 10 skipped (testy tylko-PostgreSQL); PostgreSQL 18: 148 passed / 8 skipped
(moduł kopii SQLite i kosztorysy Karola); pokrycie 85%; testy złote i 13 referencyjnych identyczne na obu
bazach; migracje upgrade → check → downgrade base → upgrade na obu bazach; blokada migracji sprawdzona na
prawdziwym PostgreSQL; CI zielone (macierz sqlite/postgres).

**5. Wynik E2-05 (baza 0.1.0):** ZGODNE – 24 tabele, liczby wierszy i sumy kontrolne identyczne,
silnik: 1 projekt bez różnic, 0 różnic po kwantyzacji, plik źródłowy niezmieniony, aplikacja na kopii
PostgreSQL startuje (`/api/health` OK), logowanie działa z przeniesionym hasłem (wymusza zmianę).
Baza 0.1.0 nie ma wersji ani ofert – te ścieżki (przeliczenie wersji, PDF bajt po bajcie) sprawdza
test automatyczny na bazie z wersją i ofertą.

**6. Co zostaje:** E2-05 na kopii Twojej bazy (prześlij plik); instalacja Windows bez zmian (SQLite,
P-2); PITR i kopie PostgreSQL – etap 6; ograniczenia CHECK działają tylko w PostgreSQL (w SQLite pilnuje
ich API).

**7. Czy można przejść dalej:** tak, po Twojej akceptacji – scalenie `etap-2` → `main` (0.3.0) i plan
etapu 3 (firmy, RLS) do akceptacji przed kodem.

## Przegląd końcowy etapu 1 (2026-12-05 16:30)

**1. Co zweryfikowano:** bezpieczeństwo migracji przy starcie (wniosek: dobre lokalnie, niebezpieczne
jako wzór dla produkcji – rozdzielone); konto początkowe (hasło trafiało do `start.log` – poprawione;
brak unieważniania sesji – poprawione); kopie SQLite (rzeczywiste ćwiczenie odtworzenia); parser `.env`
(brak komentarzy w linii, `export`, ciche ignorowanie błędnych linii – poprawione); pokrycie przepływów
testami; GitHub (prywatność, `.gitignore`, historia, CI, ochrona `main`); strategia bazy produkcyjnej
(D-07 b); ekspozycja danych kosztowych w 36 trasach GET (pod rolę Employee).

**2. Co poprawiono:** `python -m app.migrate` (osobny krok, jedna głowa migracji, odmowa przy
nieznanej wersji bazy, blokada równoczesnych migracji: PostgreSQL advisory lock / SQLite plik,
kopia przed migracją); aplikacja tylko sprawdza schemat (`SCHEMA_CHECK`, `strict` w produkcji),
`/api/health` sprawdza bazę i schemat; `users.token_version` – zmiana/reset hasła, dezaktywacja
i zmiana roli unieważniają tokeny; hasło startowe tylko w pliku, plik usuwany po zmianie hasła;
utwardzony parser `.env`; blokady produkcyjne w `app.seed` (D-07 b); struktura i szablon XLSX
kosztorysów referencyjnych; skrypt ćwiczenia odtworzenia; test przepływu E2E przez API.
Nowe dokumenty: BACKUP_AND_RECOVERY.md, EMPLOYEE_ROLE_SECURITY_SPEC.md, docs/reference-cases/.

**3. Jakie testy wykonano:** pełny pytest, Vitest, migracje w górę/w dół + `alembic check`, test
aktualizacji bazy 0.1.0, ćwiczenie odtworzenia z uruchomieniem aplikacji, symulacja `start.bat`,
skan historii Git pod kątem sekretów, inwentaryzacja tras GET, CI.

**4. Wyniki:** backend 143 passed / 1 skipped (kosztorysy Karola; +14 testów z syntetycznymi S02–S13, 12/12 zgodne co do grosza), pokrycie 85%; frontend 7/7;
testy złote bez zmian co do grosza; ćwiczenie odtworzenia – wszystkie kroki OK; `pip-audit`
i `npm audit` – 0; w historii Git brak sekretów; CI zielone.

**5. Pozostałe problemy:** viewer/Employee nadal widzi koszty w edytorze, API i XLSX (etap 4, spec.
gotowa); limit prób logowania i sesje w cookie HttpOnly (etap 4/7); H-01 PDF z bieżących danych firmy
(etap 5); H-05 VAT per pozycja (etap 5); M-01 narzuty kosztowe przy cenach stałych – **bez zmian, czeka
na decyzję Karola**; ochrona `main` niedostępna na darmowym planie GitHub; tagów nie da się wysłać
z tej sesji; blokada migracji PostgreSQL nieprzetestowana na PostgreSQL; `start.bat` nieuruchomiony
na Windows.

**6. Warunki akceptacji etapu 1:** (a) test nowego `start.bat` na komputerze Karola (nowa paczka po
przeglądzie); (b) decyzja w sprawie ochrony `main` (GitHub Pro) albo akceptacja procesu „tylko gałęzie
+ akceptacja”. Po akceptacji: scalenie `etap-1` → `main`, wersja 0.2.0.

**7. Do kolejnych etapów:** E1-10b kosztorysy referencyjne **rzeczywiste** (zalecane przed etapem 2; syntetyczne S02–S13 sprawdzają implementację, nie praktykę firmy), testy E2E
w przeglądarce (etap 4–5), wdrożenie roli Employee (etap 4), PITR i automatyczne testy odtworzenia
(etap 6), limit logowania i sesje serwerowe (etap 4/7), M-01 (po decyzji Karola).

## Raport z etapu 1 (2026-12-05)

**Co wykonano:** repozytorium `karolxK131/wyceny` z CI; kopie i odtwarzanie SQLite; kopia i migracje przy każdym starcie; sekrety i hasło startowe poza skryptem, wymuszona zmiana hasła; ochrona rozbicia kosztów w ofercie; wyłączenie DE/EUR flagą bez usuwania; dashboard tylko PLN; daty UTC; wspólne zakresy wartości; neutralizacja formuł w eksportach; blokada ofert z brakami cen; GET bez zapisu; Vitest i React Router 7. Szczegóły i sposób testowania: PROJECT_TASKS.md, CHANGELOG.md.

**Zmienione pliki (najważniejsze):** nowe `backend/app/{config,backup,setup_local,markets,limits}.py`, `backend/app/exports/safe.py`, `backend/.env.example`, migracja `c7a1a15554f6`, `start.bat`, `.github/workflows/ci.yml`, `frontend/src/appConfig.ts`, `frontend/src/components/ForcePasswordChange.tsx`; zmiany w `auth.py`, `models.py`, `seed.py`, `util.py`, routerach, `engine/calc.py` i `engine/models.py` (tylko ostrzeżenie o sprzęcie bez ceny), stronach frontendu (wybór rynków/walut, dashboard, oferta, hasło), README.

**Decyzje techniczne:** konfiguracja bez nowej biblioteki (własny parser `.env`); kopia SQLite przez API kopii SQLite z manifestem; DE/EUR blokowane na wejściu API (dane i kod zostają, D-02 a); zakresy liczb wyprowadzone z typów NUMERIC pod etap 2; dashboard w jednej walucie raportowej; wymuszona zmiana hasła egzekwowana po stronie serwera.

**Testy i wyniki:** backend 101/101 (pokrycie 85%, było 82%), frontend 6/6 (Vitest), `alembic check` bez różnic, migracja w górę i w dół, test aktualizacji prawdziwej bazy 0.1.0, 8 testów złotych co do grosza bez zmian, `pip-audit` 0, `npm audit` 0. Ręcznie: serwer na zaktualizowanej bazie 0.1.0 (logowanie `Admin12345` → wymuszona zmiana → praca, dashboard 27 725,08 PLN, daty z offsetem, SPA). CI zielone na każdym commicie gałęzi.

**Znane problemy (nadal otwarte):** H-01 oferta PDF renderowana ponownie z bieżących danych firmy (etap 5), H-05 VAT per pozycja (E5-06), M-01 narzuty kosztowe przy cenach stałych (zmiana algorytmu: wymaga testu porównawczego i zgody), rola podglądu nadal widzi koszty w edytorze i w XLSX (pełne ukrycie w etapie 4, D-03), M-14 limit prób logowania i unieważnianie sesji (etap 4/7). `start.bat` sprawdzony logicznie i na Linuksie (te same polecenia), nie uruchomiony na Windows.

**Pozostałe ryzyka:** E1-10b – brak prawdziwych kosztorysów do testów porównawczych; pierwsze uruchomienie nowego `start.bat` u Karola wyloguje użytkowników (nowy klucz) i poprosi o zmianę hasła `Admin12345`.

**Następny rekomendowany krok:** test `start.bat` na komputerze Karola (aktualizacja istniejącej instalacji), przesłanie kosztorysów (D-14), akceptacja etapu 1 i scalenie `etap-1` do `main`, potem etap 2 (PostgreSQL).

## Raport z etapu 0

**Co wykonano:** przegląd całego kodu (backend ~4,6 tys. linii, frontend ~4,4 tys.), uruchomienie testów, migracji, buildu i lintera, uruchomienie aplikacji z danymi demo, 15 testów celowanych hipotez, sprawdzenie fizycznego zapisu kwot w SQLite, skan zależności.

**Zmienione pliki:** żadne pliki aplikacji. Dodane dokumenty w `docs/`: MASTER_AUDIT, PROJECT_AUDIT, CURRENT_ARCHITECTURE, TARGET_ARCHITECTURE, DATABASE_SCHEMA, MIGRATION_PLAN, SECURITY_PLAN, TECHNICAL_DECISIONS, IMPLEMENTATION_STATUS, PRODUCT_ROADMAP, PROJECT_TASKS, TECHNICAL_DOCUMENTATION, API_DOCUMENTATION, TESTING_REPORT, SECURITY_REPORT, DEPLOYMENT_GUIDE, CHANGELOG, `audit/probe.py`.

**Decyzje techniczne:** tylko propozycje (ADR-001…011). Zaakceptowany przez Karola jest jedynie model „jedna aplikacja, wiele firm” (master prompt).

**Testy i wyniki:** 34/34 testy zaliczone, pokrycie backendu 82%, `alembic check` bez różnic, build OK, `pip-audit` bez podatności, `npm audit`: React Router 1 high + 1 moderate. 13 problemów potwierdzonych na działającej aplikacji (TESTING_REPORT.md §3).

**Znane problemy:** 3 CRITICAL, 9 HIGH, 20 MEDIUM, 10 LOW (MASTER_AUDIT.md).

**Pozostałe ryzyka:** utrata danych w instalacji lokalnej do czasu zadań E1-03/E1-04; brak repozytorium. Otwarte: D-10 (etap 4), D-12 (etap 8), D-11 (księgowy).

**Decyzje Karola (2026-12-05 14:22):** zapisane w TECHNICAL_DECISIONS §2–3. Najważniejsze zmiany w planie: produkcja startuje z pustą bazą (D-07 b), DE/EUR wyłączone flagą bez usuwania (D-02 a, W-1), VAT przypisywany do pozycji i historia stawek/narzutów/VAT (W-3, E5-06/E5-07), PITR z RPO ≤ 15 min (D-08).

**Następny rekomendowany krok:** akceptacja audytu i rozpoczęcie etapu 1 od E1-03 (kopia), E1-04 (migracje przy starcie), E1-05 (sekrety), E1-06 (oferta). Równolegle: podłączenie GitHuba (D-13).
