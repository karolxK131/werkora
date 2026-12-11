# PRODUCT_ROADMAP – od MVP do SaaS dla firm elektrycznych (rynek PL)

Wersja 2.1, 2026-12-05 (po decyzjach Karola D-01…D-14, zob. TECHNICAL_DECISIONS §2–3). Zastępuje wersję 1 z tego samego dnia: plan ułożony według etapów 0–8 z master promptu „ELECTRICAL ESTIMATING SaaS”. Identyfikatory problemów (C-, H-, M-, L-) – MASTER_AUDIT.md. Decyzje (D-) i ADR – TECHNICAL_DECISIONS.md. Zadania szczegółowe ze statusami – PROJECT_TASKS.md. Stan etapów – IMPLEMENTATION_STATUS.md.

**Nakład** w osobodniach jednego doświadczonego programisty, zakres „od–do”. To szacunek z analizy kodu, nie zobowiązanie. Rozrzut wynika głównie z decyzji, które jeszcze nie zapadły. **Trudność:** N – niska, Ś – średnia, W – wysoka.

## Przegląd

| Etap | Cel | Nakład | Trudność | Zależy od | Decyzje |
|---|---|---:|:-:|---|---|
| 0. Audyt techniczny | stan faktyczny, ryzyka, plan | zrobione | – | – | – |
| 1. Stabilizacja MVP | dane bezpieczne, sekrety, konfiguracja, walidacja, testy złote, CI | 10–15 | Ś | 0 | D-02, D-13, D-14 |
| 2. SQLite → PostgreSQL | schemat PG (NUMERIC), skrypt przenoszenia kopii na dev/staging z weryfikacją, testy na PG; produkcja startuje pusta | 5–8 | Ś | 1 | D-05, D-07 |
| 3. Multi-tenancy | firmy, członkostwa, `tenant_id`, RLS, role bazy, izolacja plików | 15–22 | W | 2 | D-04, D-06 |
| 4. System użytkowników | rejestracja, sesje, reset hasła, zaproszenia, role, zmiana firmy | 12–18 | Ś–W | 3 | D-03, D-10 |
| 5. Historia i niezmienność | zatwierdzanie wersji, archiwum PDF w S3, historia zestawów i stawek, VAT per pozycja, testy | 10–15 | Ś | 3, 4 | D-11 |
| 6. Infrastruktura produkcyjna | Docker, staging, produkcja, HTTPS, S3, kopie, monitoring, CI/CD | 10–15 | Ś | 2–5 | D-01, D-08, D-09 |
| 7. Bezpieczeństwo i RODO | przegląd ASVS, limity, nagłówki, RODO, procedury | 8–12 | Ś | 6 | – |
| 8. Płatności i administracja SaaS | plany, subskrypcje, webhooki, limity, panel operatora | 12–18 | Ś–W | 7 | D-12 |

**Razem etapy 1–8: około 80–125 osobodni**, czyli 4–6 miesięcy pracy jednej osoby. Pilotaż w firmach i komercjalizacja (etap 9+) są dodatkowo.

### Zmiany względem wersji 1 planu

- **Model wdrożenia rozstrzygnięty:** jedna aplikacja dla wielu firm, użytkownik w kilku firmach (dawna decyzja „SaaS czy instancja na firmę” jest zamknięta).
- **PostgreSQL przed multi-tenancy** (osobny etap 2). RLS istnieje tylko w PostgreSQL.
- **Rynek DE obniżony:** §13b UStG, oferty DE i dashboard wielowalutowy przesunięte za komercjalizację na rynku PL. Kod DE zostaje do Twojej decyzji (D-02, ADR-010).
- **Nowe zakresy:** system użytkowników z zaproszeniami i rolami Owner/Admin/Estimator/Employee, storage S3, środowiska dev/staging/prod, płatności i panel operatora SaaS.
- **Etapy „Baza materiałów” i „UX/UI”** z wersji 1 rozłożone: poprawki potrzebne do niezmienności (historia zestawów) w etapie 5, import wsadowy i UX w pilotażu (etap 9).
- Większy nakład łączny (80–120 zamiast 72–114 osobodni) z powodu użytkowników w wielu firmach, płatności i środowisk.

---

## Etap 1. Stabilizacja MVP (na SQLite)

Cel: bezpieczne dane i sekrety, uporządkowana konfiguracja, testy porównawcze przed jakąkolwiek zmianą techniczną. **Bez zmian w algorytmach obliczeń.**

| ID | Opis | Problem | Nakład | Kryteria ukończenia | Testowanie |
|---|---|---|---|---|---|
| E1-02 | Prywatne repozytorium Git z kodem 0.1.0 | ryzyko | 0,5 | historia od 0.1.0, `.gitignore` bez sekretów | klon + testy |
| E1-03 | `backup.bat` / `restore.bat` (spójna kopia SQLite, rotacja) | C-02 | 1–1,5 | odtworzenie daje identyczne sumy | test automatyczny + próba u Karola |
| E1-04 | `start.bat`: kopia → `alembic upgrade head` → start | C-03 | 0,5–1 | aktualizacja bez usuwania bazy | test na bazie z 0.1.0 |
| E1-05 | Sekrety: losowy `SECRET_KEY` w `.env` poza repo, losowe hasło startowe, wymuszenie zmiany hasła | H-04 | 1 | brak sekretów w skryptach i repo | test startu, test API |
| E1-06 | Ujawnianie kosztów w ofercie tylko dla edytora | H-02 | 0,25 | viewer → 403 | test ról |
| E1-07 | Rynek DE i EUR wyłączone dla użytkowników flagą `ENABLED_MARKETS=PL` (bez usuwania kodu i danych, W-1); dashboard liczy tylko PLN, dane EUR oznaczone jako archiwalne | H-03, D-02 | 0,5–1 | brak sumowania PLN z EUR, nie da się utworzyć projektu DE, włączenie flagi przywraca DE | test API z flagą wł./wył. |
| E1-08 | Daty w API z offsetem UTC | M-05 | 0,5 | poprawne godziny w historii | test formatu |
| E1-09 | CI: lint (ruff, oxlint), typy, testy, `alembic check`, build, `pip-audit`, `npm audit` | H-06 | 1–1,5 | zielony pipeline | celowo zepsuty test |
| E1-10 | Testy złote silnika (ADR-011): projekt demo + 10–15 rzeczywistych kosztorysów od Karola (D-14) + wyniki z kopii obecnej bazy (po pełnej kopii i weryfikacji, W-4) | zasada 4 | 1–1,5 | wyniki zapisane, porównanie w CI | `pytest` |
| E1-11 | Konfiguracja: moduł ustawień z walidacją przy starcie, `.env.example`, tryby dev/prod | H-04, L-08 | 0,5–1 | start odmawia przy brakach w trybie prod | test startu |
| E1-12 | Ujednolicona walidacja: zakresy liczb, współczynniki > 0, długości tekstów | M-04, H-07 | 1 | błędne dane → 422 | testy API |
| E1-13 | Neutralizacja formuł w XLSX/CSV | M-06 | 0,5 | brak formuł z danych | test eksportu |
| E1-14 | Ostrzeżenia o brakach cen sprzętu i robocizny (bez zmiany kwot) | M-02 | 0,5–1 | ostrzeżenie widoczne | test silnika |
| E1-15 | Porządki: duplikaty (tworzenie z projektu vs duplikowanie, importy w funkcjach), GET bez zapisu | L-05, M-16 | 0,5–1 | testy złote bez różnic | pełne testy |
| E1-16 | Frontend: Vitest + pierwsze testy (Editable, api.ts), React Router 7 | H-06, M-20 | 1–1,5 | testy w CI, `npm audit` bez high | CI |

**Kryterium etapu:** P0 zrobione, testy złote zielone, Karol wykonał kopię i odtworzenie u siebie.

## Etap 2. Migracja SQLite → PostgreSQL

Szczegóły: MIGRATION_PLAN.md §2.

| ID | Opis | Nakład | Kryteria ukończenia | Testowanie |
|---|---|---|---|---|
| E2-01 | Rewizja Alembic dla PostgreSQL (JSONB, timestamptz, CHECK, pg_trgm) | 1–1,5 | `upgrade` + `check` na pustej bazie | CI |
| E2-02 | Testy całego zestawu na PostgreSQL w CI | 1–2 | wszystkie testy zielone na obu bazach | CI |
| E2-03 | Skrypt migracji: kopia, źródło tylko do odczytu, kwantyzacja kwot, zachowanie id, sekwencje, jedna transakcja, `migration_runs` | 2–3 | idempotentny, nie dopisuje do niepustej bazy | testy skryptu na kopii |
| E2-04 | Raport weryfikacji: liczby rekordów, sumy kontrolne, wyniki silnika per projekt i wersja, próbka PDF | 1–1,5 | 100% zgodności | raport |
| E2-05 | Przeniesienie kopii obecnej bazy na dev/staging (nie do produkcji, D-07 b) i raport zgodności | 0,5 | raport zgodności | ręcznie |

## Etap 3. Multi-tenancy

Szczegóły: TARGET_ARCHITECTURE.md §2, MIGRATION_PLAN.md §3.

| ID | Opis | Nakład | Kryteria ukończenia | Testowanie |
|---|---|---|---|---|
| E3-01 | Tabele `tenants`, `tenant_members`, `invitations`; `tenant_id` (nullable) we wszystkich tabelach danych | 2–3 | migracja A bez utraty danych | test migracji |
| E3-02 | Skrypt: firma nr 1, członkostwa z obecnych użytkowników, uzupełnienie `tenant_id` (dev/staging i instalacje testowe; produkcja startuje pusta, D-07 b) | 1–1,5 | 0 wierszy bez firmy, wyniki silnika identyczne | testy złote |
| E3-03 | Kontekst firmy: middleware, repozytoria z filtrem, `SET LOCAL app.tenant_id` | 4–6 | każde zapytanie w kontekście firmy | testy API |
| E3-04 | Migracja B: NOT NULL, unikalności złożone, RLS + FORCE, role bazy (owner / app NOBYPASSRLS) | 2–3 | aplikacja działa na roli bez BYPASSRLS | test: zapytanie bez kontekstu = 0 wierszy |
| E3-05 | Ustawienia firmy, współczynniki i biblioteka startowa per firma (D-06 a): kopia bez cen z katalogu bazowego, odnośnik `catalog_ref` do źródła pod przyszłą synchronizację (W-2) | 2–3 | nowa firma ma własną, niezależną bibliotekę | testy API + izolacja |
| E3-06 | Generowane testy izolacji: 2 firmy × wszystkie trasy × odczyt/zmiana | 2–3 | 0 przecieków | CI |
| E3-07 | Dokumentacja modelu firm i przepływu autoryzacji | 0,5–1 | dokument zgodny z kodem | przegląd |

## Etap 4. System użytkowników

| ID | Opis | Nakład | Kryteria ukończenia | Testowanie |
|---|---|---|---|---|
| E4-01 | Sesje serwerowe w cookie HttpOnly + CSRF, wylogowanie (ADR-005) | 2–3 | unieważnianie sesji działa | testy API |
| E4-02 | Rejestracja z weryfikacją e-maila, zakładanie firmy (Owner) | 2–3 | nowa firma w < 5 min | E2E |
| E4-03 | Reset hasła, limity prób (dostawca e-maili D-10) | 1–2 | token jednorazowy 1 h, limit 5/min | testy API |
| E4-04 | Zaproszenia: wysyłka, akceptacja, wygaśnięcie, cofnięcie | 2–3 | zaproszony dołącza z właściwą rolą | testy API + E2E |
| E4-05 | Role Owner/Admin/Estimator/Employee egzekwowane w backendzie (D-03) | 2–3 | macierz uprawnień pokryta testami | testy trasa × rola |
| E4-06 | Zmiana aktywnej firmy, zarządzanie członkami, odbieranie uprawnień | 1,5–2 | odebranie członkostwa natychmiast odcina dostęp | testy API |
| E4-07 | UI: logowanie, rejestracja, przełącznik firmy, członkowie | 1,5–2 | – | E2E |

## Etap 5. Historia i niezmienność kosztorysów

| ID | Opis | Nakład | Kryteria ukończenia | Testowanie |
|---|---|---|---|---|
| E5-01 | Storage S3 (dev: MinIO), moduł `documents`, izolacja per firma | 1,5–2 | pliki tylko przez backend z kontrolą firmy | testy izolacji plików |
| E5-02 | Archiwalna oferta: PDF w S3, SHA-256, opcje, numer unikalny w firmie | 1,5–2 | ponowne pobranie = identyczne bajty | test API |
| E5-03 | Zatwierdzanie wersji i blokada edycji po wysłaniu | 1,5–2 | zatwierdzona wersja tylko do odczytu | testy API |
| E5-04 | Historia składu zestawów | 1,5–2 | każda wersja zestawu odtwarzalna | testy API |
| E5-05 | Testy z §11 promptu: zmiana cen, stawek, marży, VAT, edycja, odtworzenie wersji | 1–1,5 | wszystkie zielone | `pytest` |
| E5-06 | Po potwierdzeniu z księgowym (D-11): stawka VAT przypisywana do pozycji (8%/23%), sumy VAT per stawka w ofercie i XLSX, konfigurowalne zachowanie cen stałych wobec narzutów | 3–4 | wyniki zgodne z przykładami księgowego, różnice wobec testów złotych zaakceptowane | testy porównawcze |
| E5-07 | Historia zmian stawek robocizny, współczynników, domyślnych narzutów i stawek VAT (W-3) | 1,5–2 | każda zmiana z datą, autorem i poprzednią wartością | testy API |

## Etap 6. Infrastruktura produkcyjna

| ID | Opis | Nakład | Kryteria ukończenia | Testowanie |
|---|---|---|---|---|
| E6-01 | Dockerfile, compose (dev), konfiguracje dev/staging/prod | 2 | wdrożenie jednym poleceniem | próba na czystym serwerze |
| E6-02 | Hosting UE (D-01), Caddy z HTTPS, sekrety poza repo | 1,5–2 | ocena A w teście TLS | skan |
| E6-03 | PostgreSQL produkcyjny z PITR: archiwizacja WAL (np. pgBackRest/wal-g) do S3 innego dostawcy, kopia pełna dzienna | 2–3 | RPO ≤ 15 min, RTO ≤ 4 h (D-08) | ćwiczenie odtworzenia do punktu w czasie, z pomiarem czasu |
| E6-04 | Logi JSON, health z bazą, monitoring błędów i dostępności (D-09) | 1,5–2 | alert przy awarii | test wyłączenia bazy |
| E6-05 | CI/CD: obraz, staging automatycznie, produkcja po zatwierdzeniu, migracje w pipeline | 2–3 | wdrożenie z wycofaniem | próba |
| E6-06 | Procedury: aktualizacja, odtworzenie aplikacji i bazy po awarii | 1–2 | przetestowane na stagingu | ćwiczenie |

## Etap 7. Bezpieczeństwo i RODO

Szczegóły: SECURITY_PLAN.md.

| ID | Opis | Nakład | Kryteria ukończenia |
|---|---|---|---|
| E7-01 | Przegląd ASVS L2 i poprawki | 2–3 | brak otwartych CRITICAL/HIGH |
| E7-02 | Rate limiting całego API, limity rozmiaru, upload | 1–1,5 | testy limitów |
| E7-03 | Nagłówki (CSP, HSTS…), `/docs` na produkcji | 0,5–1 | skan bez uwag krytycznych |
| E7-04 | RODO: eksport i anonimizacja danych klienta, usuwanie firmy, retencja | 2–3 | funkcje działają, opisane |
| E7-05 | Procedura incydentów, rejestr przetwarzania (wsparcie dla prawnika) | 1 | dokumenty |
| E7-06 | Skan DAST na stagingu, test penetracyjny (zewnętrzny) | 1–2 + zewn. | raport bez CRITICAL/HIGH |

## Etap 8. Płatności i administracja SaaS

| ID | Opis | Nakład | Kryteria ukończenia |
|---|---|---|---|
| E8-01 | Porównanie operatorów płatności dla polskiego rynku (D-12) | 1 | rekomendacja zaakceptowana |
| E8-02 | Plany, subskrypcje, okresy próbne, statusy płatności | 3–4 | testy API |
| E8-03 | Webhooki: weryfikacja podpisu, idempotencja, kolejka ponowień | 2–3 | testy z powtórzonymi zdarzeniami |
| E8-04 | Limity planu (użytkownicy, funkcje), zawieszanie i przywracanie (tylko odczyt) | 2–3 | testy API |
| E8-05 | Panel operatora SaaS (firmy, plany, statusy, dziennik) | 3–5 | E2E |
| E8-06 | Rozdzielenie faktur abonamentowych od dokumentów firm | 1–2 | brak wspólnych tabel i numeracji |

## Etap 9+. Pilotaż, komercjalizacja, rozwój

Pilotaż z 2–3 firmami (w tym Twoją), sesje UX z kosztorysantami i poprawki, import cenników wsadowo (M-19), raporty per piętro/pomieszczenie, edytor tekstów oferty. Potem: przedmiar z PDF, integracje z hurtowniami, rozliczenie powykonawcze, moduł AI, ewentualnie rynek DE. Każda funkcja dopiero po specyfikacji i z kryteriami akceptacji.
