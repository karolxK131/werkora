# Plan etapu 6 – infrastruktura produkcyjna

Stan: **zaakceptowany 2026-12-06 01:06 z I-1…I-6; 6a wykonana (raport cząstkowy w IMPLEMENTATION_STATUS), 6b czeka na konta i domenę**. Wersja bazowa: 0.7.0 (`main`, etap 5 scalony). Gałąź: `etap-6`.
Zasada jak dotąd: bez kodu przed akceptacją planu, raport po każdej części, scalenie do `main` tylko po
Twojej pisemnej akceptacji i zielonym CI.

## 1. Cel

Aplikacja działa na jednym serwerze w UE (D-01) pod Twoją domeną z HTTPS. Baza PostgreSQL ma ciągłą kopię
(PITR) w magazynie **innego dostawcy**, z udokumentowanym i zmierzonym odtworzeniem: RPO ≤ 15 min,
RTO ≤ 4 h (D-08). Błędy trafiają do Sentry w regionie UE (D-09), awaria bazy lub aplikacji wywołuje alert.
Wdrożenie nowej wersji i powrót do poprzedniej to jedno polecenie, a migracje są osobnym krokiem.

Poza zakresem: rejestracja i e-maile (4b), RODO i przegląd bezpieczeństwa (etap 7), płatności (etap 8),
wysoka dostępność (drugi serwer, replikacja) – po pilotażu, jeśli będzie potrzebna.

## 2. Stan wyjściowy (0.7.0) – sprawdzony w kodzie

| Obszar | Dziś | Brak |
|---|---|---|
| Uruchamianie | Windows: `start.bat` + SQLite; dev: `docker-compose.yml` tylko z bazą (postgres:16) | obraz aplikacji, compose produkcyjny, Caddy |
| Migracje | osobny krok `python -m app.migrate`, aplikacja nie migruje, ścisłe sprawdzenie schematu | zadanie migracji w procesie wdrożenia |
| Baza | role `wyceny_app` (bez obejścia RLS) i właściciel schematu, `app.db_roles` | PostgreSQL produkcyjny, archiwizacja WAL, kopie pełne, ćwiczenie PITR |
| Pliki ofert | dysk albo S3 (`STORAGE_BACKEND=s3`), `app.documents check` | magazyn produkcyjny + kopia u innego dostawcy |
| Kopie | `app.backup` (SQLite/pliki), ćwiczenie odtworzenia w `docs/audit` | PITR, kopia poza serwerem, pomiar czasu odtworzenia |
| Monitoring | `/api/health` bez sprawdzenia bazy, logi tekstowe | health z bazą, logi JSON, Sentry, alerty |
| CI | testy SQLite / PostgreSQL / PostgreSQL+RLS+S3, frontend | budowa obrazu, staging, wdrożenie z wycofaniem |

## 3. Zestawienie dostawców (D-01) – ceny netto z 5–6.12.2026, do sprawdzenia przy zamówieniu

**Serwer (4 vCPU, 8 GB RAM wystarczy na pilotaż razem ze stagingiem):**

| Dostawca | Plan | Cena / mies. | Lokalizacja | Uwagi |
|---|---|---|---|---|
| **OVHcloud** | VPS-2 (4 vCPU, 8 GB, 75 GB NVMe) | ok. 8,50 USD | **Polska** | codzienne kopie VPS w cenie, ruch bez limitu, faktura i wsparcie po polsku |
| Hetzner Cloud | CX33 (4 vCPU, 8 GB, 80 GB) | 8,49 EUR | Niemcy / Finlandia | po podwyżkach z 2026 nadal tani, ale **plany CX były niedostępne do zamówienia** (stan 26.11.2026); CPX22 (2 vCPU, 4 GB) 16–19 EUR |
| Scaleway | – | nie porównywałem szczegółowo | Polska (Warszawa), Francja, Holandia | sens rozważyć jako zapasowego |

**Magazyn kopii (inny dostawca niż serwer):**

| Dostawca | Cena | Uwagi |
|---|---|---|
| **Hetzner Object Storage** | 6,49 EUR / mies. z 1 TB i 1 TB ruchu | Niemcy/Finlandia, **blokada obiektów (object lock)** – kopii nie da się skasować nawet z przejętego serwera |
| Scaleway Object Storage (Warszawa) | ok. 0,015 EUR/GB (Multi-AZ), 75 GB ruchu w cenie | dobry jako magazyn plików ofert blisko klientów |

Orientacyjny koszt pilotażu: **ok. 60–80 zł netto miesięcznie** (serwer + magazyn kopii) + domena; Sentry
w planie bezpłatnym na start.

## 4. Zadania

Podział na dwie części z raportem cząstkowym. **6a nie wymaga od Ciebie niczego** – wszystko powstaje
i jest testowane w CI i w kontenerach. **6b wymaga kont u dostawców i domeny** (patrz §6).

### 6a – przygotowanie (bez serwera)

| ID | Zakres | Kryterium | Test |
|---|---|---|---|
| E6-01 | Obraz Docker: frontend zbudowany w obrazie, backend jako użytkownik bez uprawnień root; `compose.prod.yml`: Caddy, aplikacja, zadanie migracji, PostgreSQL 18 z WAL-G; konfiguracje dev/staging/prod wyłącznie przez zmienne środowiskowe (sekrety poza repo, `.env.example` bez wartości) | „czysty” serwer → działająca aplikacja jednym poleceniem | CI: budowa obrazu, start compose, test dymny (logowanie, projekt, PDF z archiwum) |
| E6-03a | PITR: archiwizacja WAL co ≤ 60 s (`archive_timeout`), kopia pełna dziennie, retencja 14 dni, kopie plików ofert do tego samego magazynu; skrypt odtworzenia do punktu w czasie i do nowej maszyny | RPO ≤ 15 min, odtworzenie zmierzone | CI z magazynem S3 (SeaweedFS): zapis danych → kopia → „awaria” → odtworzenie do minuty sprzed awarii, porównanie sum i SHA-256 plików, czas |
| E6-04a | `/api/health` (proces żyje) i `/api/ready` (baza + magazyn); logi JSON z identyfikatorem żądania, bez haseł, tokenów i danych klientów; Sentry włączane zmienną `SENTRY_DSN` (bez niej wyłączone), z usuwaniem danych osobowych przed wysłaniem | błąd testowy trafia do Sentry bez danych osobowych | testy jednostkowe filtra, test wyłączenia bazy → `ready` = 503 |
| E6-05a | CI: obraz publikowany w prywatnym rejestrze GitHub (GHCR) z numerem wersji; skrypt wdrożenia: kopia → migracja → nowa wersja → test dymny → przy błędzie powrót do poprzedniego obrazu | wdrożenie i wycofanie bez ręcznych kroków na serwerze | próba na środowisku testowym w CI |

### 6b – serwer (po kontach i domenie)

| ID | Zakres | Kryterium | Test |
|---|---|---|---|
| E6-02 | Serwer: logowanie tylko kluczem SSH, zapora (tylko 22/80/443), automatyczne poprawki bezpieczeństwa; Caddy z certyfikatem Let's Encrypt, HSTS | ocena **A** w teście TLS (SSL Labs) | skan |
| E6-05b | Staging na tym samym serwerze (osobna baza, rola, prefiks magazynu, subdomena), wdrażany automatycznie z gałęzi; produkcja tylko ręcznym uruchomieniem z wybraną wersją | wdrożenie produkcji po Twoim OK | próba wdrożenia i wycofania |
| E6-03b | Ćwiczenie odtworzenia na prawdziwych kopiach: odtworzenie produkcji na **nowym serwerze** do punktu w czasie, z pomiarem | RTO ≤ 4 h, RPO ≤ 15 min, protokół z czasami | ćwiczenie |
| E6-04b | Alerty: brak odpowiedzi aplikacji, brak świeżej kopii/WAL > 15 min, błędy – e-mail/telefon do Ciebie | alert przy wyłączeniu bazy | test wyłączenia |
| E6-06 | Procedury: aktualizacja, wycofanie, odtworzenie po awarii serwera, rotacja sekretów – krok po kroku w DEPLOYMENT_GUIDE i BACKUP_AND_RECOVERY | przetestowane na stagingu | ćwiczenie |

Produkcja startuje z **pustą bazą** (D-07); pierwszą firmę zakładasz Ty poleceniem operatora (bez danych
demo).

Nakład (roadmapa): ok. 10–14 osobodni; 6a ok. 6–8, 6b ok. 4–6 (plus czas na Twoje konta i DNS).

## 5. Decyzje do potwierdzenia

| ID | Pytanie | Rekomendacja |
|---|---|---|
| I-1 | Dostawca serwera | **OVHcloud VPS w Polsce** (4 vCPU/8 GB): dane w Polsce, niska cena, wsparcie po polsku; Hetzner jako alternatywa, gdy plany CX będą dostępne |
| I-2 | Magazyn kopii | **Hetzner Object Storage z blokadą obiektów** (inny dostawca niż serwer, kopii nie da się usunąć z serwera); pliki ofert – magazyn S3 u dostawcy serwera, z kopią do Hetznera |
| I-3 | Narzędzie PITR | **WAL-G** (aktywnie rozwijany, wydanie 3.0.10 z 18.11.2026, natywne S3). pgBackRest w kwietniu 2026 ogłosił koniec rozwoju, w maju projekt uratowali sponsorzy – działa, ale wolę uniknąć tego ryzyka |
| I-4 | Staging | **na tym samym serwerze** (osobna baza, rola i subdomena) – tańsze; osobny serwer, gdy pojawią się prawdziwi klienci |
| I-5 | Alerty | Sentry (UE, Frankfurt) na błędy i monitor zadania kopii + prosty zewnętrzny monitor dostępności; powiadomienia na Twój e-mail |
| I-6 | Wersja PostgreSQL | **zostajemy przy 18** (wsparcie do 2030); 19 dopiero po kilku wydaniach poprawkowych i osobnym teście |

## 6. Czego potrzebuję od Ciebie (dopiero do 6b)

1. Konto u wybranego dostawcy serwera i u dostawcy magazynu kopii (zakładasz Ty – płatność i umowa
   powierzenia danych są na Twoją firmę); dostęp dla mnie przez klucz SSH / klucze API o ograniczonych
   uprawnieniach.
2. **Domena** (ta sama posłuży do e-maili w 4b): rekordy DNS `A` dla aplikacji i stagingu.
3. Konto Sentry z regionem **UE** – wybór regionu przy zakładaniu organizacji jest nieodwracalny.
   Uwaga: dane kont i ustawień organizacji Sentry są w USA; zdarzenia błędów – w UE.
4. Adres e-mail / telefon do alertów.

## 7. Kryteria akceptacji etapu 6

1. Wdrożenie na czysty serwer jednym poleceniem; wycofanie do poprzedniej wersji jednym poleceniem.
2. HTTPS z oceną A; sekrety tylko na serwerze, nie w repozytorium ani w obrazie.
3. Ćwiczenie PITR na serwerze: RPO ≤ 15 min, RTO ≤ 4 h, protokół z czasami; sumy kosztorysów i SHA-256
   ofert po odtworzeniu identyczne.
4. Alert przy awarii bazy i przy braku świeżej kopii.
5. Testy jak dotąd zielone we wszystkich wariantach; silnik obliczeń i M-01 bez zmian.
6. Raport etapu i Twoja akceptacja przed scaleniem (0.8.0) i etapem 7.

## 8. Ryzyka

| Ryzyko | Zabezpieczenie |
|---|---|
| Jeden serwer = pojedynczy punkt awarii | kopie u innego dostawcy + ćwiczone odtworzenie na nowym serwerze w ≤ 4 h |
| Przejęcie serwera i skasowanie kopii | blokada obiektów w magazynie kopii, klucz serwera bez prawa usuwania |
| Dostępność i ceny tanich VPS (podwyżki 2026) | konfiguracja niezależna od dostawcy (Docker, S3), alternatywa w zestawieniu |
| Limit miejsca w prywatnym rejestrze GitHub | przechowujemy kilka ostatnich wersji obrazu |
| Dane osobowe w logach / Sentry | filtr przed wysłaniem, test na przykładowym błędzie |

## 9. Wycofanie

Etap 6 nie zmienia logiki aplikacji ani schematu danych (poza ewentualnym `/api/ready`). Instalacja
lokalna na Windows (SQLite, `start.bat`) działa jak dotąd.

## Źródła (ceny i stan narzędzi)

- Hetzner Cloud – ceny i dostępność: https://ployz.dev/blog/hetzner-pricing (stan 26.11.2026)
- Hetzner Object Storage: https://www.hetzner.com/storage/object-storage/pricing/
- OVHcloud VPS w Polsce: https://www.ovhcloud.com/en/vps/vps-poland/
- Scaleway Object Storage: https://www.scaleway.com/en/pricing/storage/
- WAL-G 3.0.10: https://postgresql.org/about/news/wal-g-3010-released-3448
- pgBackRest – historia utrzymania: https://pgbackrest.org/news.html
- Sentry – region danych: https://docs.sentry.io/organization/data-storage-location/
