# TECHNICAL_DECISIONS – decyzje architektoniczne

Format: krótkie ADR (kontekst → decyzja → uzasadnienie → konsekwencje). Status: **Zaakceptowana** (potwierdzona przez Karola), **Proponowana** (czeka na akceptację), **Odrzucona**.
Część 2 zawiera decyzje biznesowe i techniczne. **Odpowiedzi Karola z 2026-12-05 14:22 są wpisane w kolumnie „Decyzja Karola”.** Część 3: dodatkowe wymagania z tej samej wiadomości.

## 1. Rejestr ADR

### ADR-001. Zachowujemy obecny stack (FastAPI, SQLAlchemy, Alembic, React + TS, Mantine)
- **Status:** Proponowana.
- **Kontekst:** master prompt zaleca zachowanie frameworka, jeśli nie ma przeciwwskazań.
- **Decyzja:** brak zmiany frameworków. Frontend już jest w TypeScript.
- **Uzasadnienie:** stack jest aktualny, typowany, ma ORM i migracje, a silnik jest odseparowany i przetestowany. Zmiana nie daje korzyści, a kosztuje przepisanie.
- **Konsekwencje:** aktualizacje wersji głównych (React Router 7, Mantine 9) robimy osobno, z testami, gdy będą potrzebne.

### ADR-002. Modularny monolit, Docker Compose, bez Kubernetes i mikroserwisów
- **Status:** Proponowana.
- **Kontekst:** zespół jednoosobowy, początkowo kilka–kilkadziesiąt firm.
- **Decyzja:** jedna aplikacja podzielona na moduły (identity, tenancy, catalog, estimating, documents, billing, admin), jeden obraz, wdrożenie przez Docker Compose.
- **Uzasadnienie:** najprostsza obsługa, jedno wdrożenie, transakcje w jednej bazie. Skalowanie poziome procesów aplikacji jest możliwe bez zmiany architektury.
- **Konsekwencje:** granice modułów pilnowane w kodzie (importy tylko przez serwisy). Kubernetes do rozważenia dopiero przy realnej potrzebie wielu serwerów.

### ADR-003. Multi-tenancy: wspólna baza i schemat, `tenant_id` + RLS
- **Status:** Zaakceptowana co do modelu „jedna aplikacja, wiele firm” (master prompt 2026-12-05). Szczegóły techniczne proponowane.
- **Warianty:** (a) wspólny schemat + `tenant_id` + RLS; (b) schemat PostgreSQL na firmę; (c) baza na firmę.
- **Decyzja:** (a).
- **Uzasadnienie:** jedna migracja dla wszystkich firm, proste raporty operatora, niski koszt. RLS daje drugą warstwę ochrony w razie błędu w kodzie. (b) i (c) komplikują migracje i kopie przy wielu firmach, a ich przewagi (twarda izolacja) nie są wymagane.
- **Konsekwencje:** każda tabela danych ma `tenant_id NOT NULL` i indeks złożony. Aplikacja łączy się rolą bez `BYPASSRLS`. Konieczne testy izolacji dla każdej trasy.

### ADR-004. Identyfikatory w API
- **Status:** Proponowana.
- **Decyzja:** zachowujemy obecne całkowite klucze główne (kompatybilność wersji JSON i danych), dodajemy `tenant_id UUID`. Dostęp zawsze przez filtr firmy + RLS. Publiczne identyfikatory dokumentów (linki do pobrania) jako UUID.
- **Uzasadnienie:** zmiana wszystkich kluczy na UUID to duża migracja bez proporcjonalnej korzyści, bo izolacja nie opiera się na nieprzewidywalności id.

### ADR-005. Sesje po stronie serwera w cookie HttpOnly zamiast JWT w localStorage
- **Status:** Proponowana.
- **Uzasadnienie:** możliwość wylogowania i unieważnienia sesji (zmiana hasła, odebranie dostępu), aktywna firma trzymana po stronie serwera, token niedostępny dla skryptów. Wymaga ochrony CSRF (double-submit token, `SameSite=Lax`).
- **Konsekwencje:** zmiana w `auth.py` i `frontend/src/api.ts`. Testy API muszą obsłużyć cookie i CSRF.

### ADR-006. Własne uwierzytelnianie (bcrypt) zamiast zewnętrznego dostawcy tożsamości
- **Status:** Proponowana.
- **Warianty:** własne konta / Keycloak (samodzielnie utrzymywany) / dostawca chmurowy (Auth0, Clerk itp.).
- **Uzasadnienie:** kod kont już istnieje, dane zostają w UE u nas, brak kosztów per użytkownik. Zewnętrzny dostawca ma sens przy wymaganiach SSO dla dużych klientów – do ponownej oceny po pilotażu.

### ADR-007. Role stałe w kodzie: owner, admin, estimator, employee
- **Status:** Zaakceptowana (D-03: Employee = tylko podgląd bez kosztów, cen zakupu, marż i rentowności).
- **Uzasadnienie:** cztery role z master promptu pokrywają potrzeby małej firmy. Tabela `roles` z uprawnieniami definiowanymi przez firmę to dodatkowa złożoność bez potwierdzonej potrzeby.
- **Mapowanie obecnych ról:** `admin` → `owner` (pierwszy administrator firmy) lub `admin`, `estimator` → `estimator`, `viewer` → `employee`.

### ADR-008. Migracja SQLite → PostgreSQL własnym skryptem przez SQLAlchemy z weryfikacją
- **Status:** Zmieniona po D-07: produkcja startuje z **pustą bazą**. Skrypt przenoszenia zostaje w mniejszym zakresie: do przeniesienia kopii obecnej bazy na środowisko dev/staging (testy porównawcze, weryfikacja zgodności SQLite/PostgreSQL), zawsze po pełnej kopii i weryfikacji danych. Bez automatycznego przenoszenia danych testowych do produkcji.
- **Uzasadnienie:** narzędzia ogólne (np. pgloader) nie znają reguł kwantyzacji kwot ani nie porównają sum kosztorysów. Własny skrypt odczyta kwoty jako `Decimal`, zachowa identyfikatory i sprawdzi wyniki silnika przed i po (MIGRATION_PLAN.md).

### ADR-009. Pliki (PDF ofert, logo) w S3, nie w bazie i nie w katalogu aplikacji
- **Status:** Proponowana.
- **Uzasadnienie:** baza zostaje mała i szybka w kopii, pliki niezależne od kontenera, wersjonowanie obiektów. Prefiks `tenants/{tenant_id}/` + kontrola w backendzie = izolacja plików.

### ADR-010. Rynek DE zostaje w kodzie, ale nie jest rozwijany
- **Status:** Zaakceptowana (D-02 a). Realizacja: konfiguracja `ENABLED_MARKETS=PL` (flaga), rynek DE i waluta EUR niewidoczne i niedostępne dla użytkowników (UI i API odrzucają tworzenie projektów DE), kod, dane i testy DE zostają, ponowne włączenie = zmiana konfiguracji.
- **Uzasadnienie:** zasada 1 (nie usuwać funkcji bez zgody). Usunięcie nic nie przyspiesza, a wyłączenie w UI jest tanie. Prace DE (§13b, oferty DE) przesunięte za komercjalizację na rynku PL.

### ADR-011. Testy porównawcze („złote”) silnika przed każdą zmianą techniczną
- **Status:** Zaakceptowana (D-14: Karol dostarczy 10–15 rzeczywistych, ręcznie policzonych kosztorysów).
- **Decyzja:** zapis wyników silnika (sumy, ceny jednostkowe każdej pozycji) dla wszystkich projektów i wersji z kopii bazy oraz z przypadków wzorcowych. Każda zmiana w etapach 1–5 musi dać identyczne wyniki, chyba że zmiana algorytmu jest zatwierdzona (wtedy różnice są raportowane i akceptowane).

## 2. Decyzje czekające na akceptację Karola

| ID | Pytanie | Warianty | Rekomendacja | Blokuje | Decyzja Karola (2026-12-05) |
|---|---|---|---|---|---|
| D-01 | Hosting w UE | Hetzner (DE/FI, tani VPS, baza samodzielnie), OVHcloud (FR/PL, usługi zarządzane), Scaleway (FR/NL/PL, usługi zarządzane), AWS/GCP region UE (drożej) | na pilotaż: jeden VPS + PostgreSQL w kontenerze z kopiami do S3 innego dostawcy; po porównaniu cen i regionów przygotuję zestawienie przed etapem 6 | etap 6 | **Zaakceptowana:** jeden VPS w UE na pilotaż. Konkretny dostawca – zestawienie przed etapem 6. |
| D-02 | Co z rynkiem DE i istniejącymi projektami w EUR | (a) ukryć w UI, kod i dane zostają; (b) usunąć | (a) | etap 1 (dashboard), etap 3 | **(a):** ukryć rynek DE i EUR dla użytkowników, zachować możliwość ponownego uruchomienia. Nie usuwać trwale. |
| D-03 | Uprawnienia roli Employee | (a) tylko podgląd bez kosztów; (b) podgląd + edycja przedmiaru bez cen; (c) inne | (a) na start | etap 4 | **(a):** Employee tylko podgląd, bez kosztów, cen zakupu, marż i rentowności. |
| D-04 | Osobna tabela `estimates` (wiele kosztorysów w jednym projekcie) | (a) zostaje „projekt = kosztorys”, warianty grupowane jak dziś; (b) rozdzielenie projekt/inwestycja ↔ kosztorysy | (a) teraz, (b) po pilotażu, jeśli użytkownicy tego potrzebują | etap 3 | **(a):** obecny model bez zmian – kilka kosztorysów (wariantów) w jednym projekcie realizowane jak dziś przez grupę wariantów; bez nowej tabeli `estimates`. |
| D-05 | Nazwy tabel | (a) zostają obecne + nowe tabele; (b) zmiana na nazwy z promptu | (a) | etap 2–3 | **(a):** obecne nazwy tabel. |
| D-06 | Biblioteka startowa dla nowej firmy | (a) kopia struktury (kategorie, normy, zestawy) bez cen przy zakładaniu firmy; (b) wspólna biblioteka globalna tylko do odczytu | (a) – dane firm w pełni niezależne | etap 3 | **(a):** każda firma dostaje własną kopię biblioteki bez cen; w przyszłości aktualizacje ze wspólnej biblioteki bazowej (zob. §3, W-2). |
| D-07 | Dane z Twojej obecnej bazy SQLite | (a) migrujemy jako firma nr 1 (Twoja); (b) zaczynamy od pustej bazy | (a), po potwierdzeniu, czy są tam prawdziwe projekty | etap 2 | **(b):** pusta baza produkcyjna. Obecna baza SQLite to głównie dane testowe – bez automatycznego przenoszenia do produkcji. |
| D-08 | Cele odtwarzania po awarii | RPO (maks. utrata danych) i RTO (czas przywrócenia) | RPO 15 min (WAL), RTO 4 h | etap 6 | **Zaakceptowana:** RPO ≤ 15 min, RTO ≤ 4 h; wymagane PITR/WAL w PostgreSQL i testy odtwarzania. |
| D-09 | Monitoring błędów | Sentry (region UE, płatny powyżej limitu) / GlitchTip (samodzielnie) | Sentry EU z filtrowaniem danych osobowych | etap 6 | **Zaakceptowana:** Sentry z przechowywaniem danych w UE i konfiguracją prywatności. |
| D-10 | Dostawca e-maili (reset hasła, zaproszenia) | dostawca z serwerami w UE (np. Brevo, Mailjet, Amazon SES w regionie UE) | do porównania; wymagany przed etapem 4 | etap 4 | **Odłożona** do etapu 4. |
| D-11 | Pozycje z ceną stałą a narzuty kosztowe (M-01) i VAT mieszany 8/23 (H-05) | zmiana algorytmu tylko z testami porównawczymi | potwierdzić z księgowym / doradcą | etap 5 | **Do potwierdzenia z księgowym.** Wymaganie: elastyczna konfiguracja cen stałych, narzutów i stawek VAT 8%/23% z przypisaniem stawki do pozycji (zob. §3, W-3). |
| D-12 | Operator płatności | porównanie przed etapem 8 (operatorzy obsługujący polski rynek, BLIK, płatności cykliczne, faktury) | – | etap 8 | **Odłożona** do etapu 8. |
| D-13 | Repozytorium | prywatne repo GitHub (zatwierdzone 2026-12-01) | podłączyć konto GitHub | etap 1 (CI) | **Zaakceptowana:** prywatne repozytorium GitHub. Wymaga podłączenia konta (Connect GitHub) – na 2026-12-05 jeszcze niepodłączone. |
| D-14 | Przypadki wzorcowe | 10–15 kosztorysów policzonych ręcznie przez Ciebie lub kosztorysanta | potrzebne do testów porównawczych | etap 1/5 | **Zaakceptowana:** Karol przygotuje 10–15 rzeczywistych, ręcznie policzonych kosztorysów. |


## 3. Dodatkowe wymagania Karola (2026-12-05)

| ID | Wymaganie | Jak realizujemy | Etap |
|---|---|---|---|
| W-1 | Nie usuwać trwale obsługi EUR ani funkcji rynku DE; wyłączyć je dla użytkowników | flaga `ENABLED_MARKETS=PL` (ADR-010), walidacja w API, ukrycie w UI, testy DE pozostają w CI | 1 |
| W-2 | Biblioteka materiałów odseparowana między firmami, z możliwością późniejszej synchronizacji ze wspólnym katalogiem | biblioteka per firma (`tenant_id`); każdy rekord kopiowany z katalogu bazowego dostaje odnośnik do źródła (`catalog_ref`, wersja źródła), żeby później dało się zaproponować aktualizacje bez nadpisywania zmian firmy. Wspólny katalog bazowy jako osobna, globalna tabela tylko do odczytu – projekt w etapie 3, synchronizacja po pilotażu | 3, 9+ |
| W-3 | Ceny, narzuty i podatki z odpowiednią precyzją i historią zmian | PostgreSQL `NUMERIC` (koniec zapisu jako REAL – H-09); historia cen materiałów już jest (tylko dopisywanie); **nowe:** historia stawek robocizny, współczynników, domyślnych narzutów i stawek VAT (tabele historii z datą obowiązywania i autorem); VAT przypisywany do pozycji (8%/23%), sumy VAT per stawka w ofercie | 1 (precyzja walidacji), 2 (NUMERIC), 5 (historia, VAT per pozycja po D-11) |
| W-4 | Przed migracją obecnej bazy pełna kopia i weryfikacja danych | każdy skrypt migracji odmawia działania bez kopii z sumą SHA-256; raport weryfikacji (liczby rekordów, sumy kontrolne, wyniki silnika) przed użyciem danych | 1–2 |
| W-5 | Nie rozpoczynać kolejnego etapu bez przedstawienia wyników poprzedniego i akceptacji | raport po każdym etapie w IMPLEMENTATION_STATUS.md i w wątku, start następnego etapu dopiero po akceptacji | wszystkie |
