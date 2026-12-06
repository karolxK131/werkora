# DEPLOYMENT_GUIDE – instalacja, aktualizacja, migracje, wycofanie

Stan: etap 6a (gałąź `etap-6`), 2026-12-06. Opisuje to, co działa dziś, i wyraźnie oznacza, czego
jeszcze brakuje. Obrazy, compose produkcyjny, PITR i skrypt wdrożenia są gotowe i przetestowane w CI;
serwer, domena, staging i alerty to etap 6b.

## 1. Zasada: migracje to osobny krok wdrożenia

- Aplikacja (`uvicorn app.main:app`) **nigdy nie zmienia schematu bazy**. Przy starcie tylko sprawdza
  zgodność schematu z kodem (`SCHEMA_CHECK`): `strict` (domyślnie w produkcji) – odmowa startu przy
  niezgodności; `warn` (lokalnie) – ostrzeżenie w logu. `/api/health` zwraca 503, gdy baza jest
  niedostępna albo schemat nieaktualny. `/api/ready` (od 6a) dodatkowo sprawdza magazyn plików ofert
  i zwraca listę wyników (`db`, `schema`, `storage`) – używa go skrypt wdrożenia.
- Schemat zmienia wyłącznie `python -m app.migrate`:
  - `--status` / `--check` (kod 3 = są migracje do wykonania) – bez zmian w bazie,
  - bez opcji: kopia (SQLite) → blokada → `alembic upgrade head` → sprawdzenie, że nic nie zostało.
- Kolejność: dokładnie jedna gałąź migracji (jedna „głowa”); dwie gałęzie zatrzymują wdrożenie.
  Baza w wersji nieznanej kodowi (np. po cofnięciu kodu) – odmowa z komunikatem.
- Równoczesne migracje: PostgreSQL – `pg_advisory_xact_lock` w `migrations/env.py` (działa także dla
  ręcznego `alembic upgrade`); SQLite – plik `wyceny.db.migrate.lock`.
- Migracje muszą być wstecznie zgodne z poprzednią wersją kodu przez jedno wydanie
  (expand → wdrożenie kodu → contract), żeby wycofanie kodu nie wymagało cofania schematu.
- Każda migracja: test `alembic upgrade` + `downgrade -1` + `alembic check` w CI i test na kopii
  prawdziwej bazy (dla SQLite: `tests/test_upgrade.py` na bazie z wersji 0.1.0).

## 2. Wariant A – Windows, SQLite (instalacja lokalna Karola)

`start.bat` przy każdym starcie: pakiety → `backend\.env` z losowym `SECRET_KEY` (jeśli brak) →
kopia bazy `python -m app.backup create --reason start` (błąd = stop) → `python -m app.migrate` →
przy pierwszym starcie konto `admin@example.com` z losowym hasłem startowym (tylko w oknie i w pliku
`backend\pierwsze-logowanie.txt`, nie w `start.log`; plik usuwany po zmianie hasła) → serwer
na `127.0.0.1:8000`.

To wygodny tryb lokalny: jeden użytkownik, jeden proces, kopia przed każdą zmianą. **Nie jest** wzorem
dla produkcji (tam migracja jest osobnym zadaniem przed uruchomieniem nowej wersji).

**Aktualizacja:** zamknij program → rozpakuj nową wersję na starą (baza i `.env` nie są w paczce) →
`start.bat`. **Wycofanie:** zamknij program → rozpakuj poprzednią paczkę → przywróć kopię sprzed
aktualizacji: `python -m app.backup restore backups\wyceny-…-start.db --yes` → `start.bat`.

Serwer nasłuchuje tylko na `127.0.0.1`. Nie zmieniaj na `0.0.0.0` przed etapem 4/6 (M-14, HTTPS).

## 2a. PostgreSQL dla programisty (od etapu 2)

```bash
docker compose -f docker-compose.dev.yml up -d                       # PostgreSQL 18, tylko 127.0.0.1
export DATABASE_URL=postgresql+psycopg://wyceny:dev-only@localhost:5432/wyceny
python -m app.migrate                                                 # pusty schemat
python -m pytest -q                                                   # testy na PostgreSQL
```

Kopia bazy SQLite na dev/staging (nigdy produkcja, D-07 b): najpierw kopia pliku i jego migracja
(`DATABASE_URL=sqlite:///KOPIA.db python -m app.migrate`), potem
`python -m app.migrate_sqlite_to_pg --source KOPIA.db --target <adres PostgreSQL> --report raport/`.
Skrypt odmówi dla `APP_ENV=production`, niepustej bazy i nieaktualnego schematu; wynik w
`raport/migration_report.md`. Ograniczenia CHECK i indeksy trigramowe istnieją tylko w PostgreSQL.

## 2b. Firmy (od etapu 3)

```bash
python -m app.tenants list
python -m app.tenants create --name "Firma X" --owner wlasciciel@firma.pl [--examples]
python -m app.tenants add-member --tenant <uuid> --email osoba@firma.pl --role estimator
```

Nowa firma dostaje bibliotekę startową bez cen; `--examples` dodaje przykłady oznaczone DEMO.
Rejestracja firm przez stronę i zaproszenia e-mail – etap 4.

**PostgreSQL – role i RLS (etap 3b, szczegóły: TENANCY_AND_AUTH.md §4–5):**

```bash
export MIGRATION_DATABASE_URL=postgresql+psycopg://wyceny_owner:HASLO@host/wyceny   # właściciel schematu
python -m app.migrate                                                              # schemat + polityki RLS
python -m app.db_roles provision --password-file /etc/wyceny/app-db-password        # rola wyceny_app
export DATABASE_URL=postgresql+psycopg://wyceny_app:HASLO@host/wyceny              # serwer API
python -m app.db_roles check                                                       # kod 0 = izolacja OK
```

W produkcji aplikacja nie wystartuje na roli SUPERUSER/BYPASSRLS ani przy tabeli firmy bez RLS.
Programista z `docker-compose.dev.yml` (rola `wyceny` = superużytkownik) zobaczy ostrzeżenie w logu –
pełny wariant z RLS: ustaw oba adresy jak wyżej (testy przechodzą wtedy w trybie RLS, jak w CI).

## 2c. Konta i sesje (od etapu 4a)

- Sesja jest w cookie `HttpOnly`; w produkcji (`APP_ENV=production`) cookie ma `Secure`, więc aplikacja musi
  działać przez HTTPS (lokalnie `http://localhost` działa w trybie development).
- Po aktualizacji do 4a **każdy loguje się ponownie** (stare tokeny w przeglądarce nie działają).
- Hasło min. 12 znaków; 5 błędnych prób w minucie blokuje konto na minutę (20 na adres IP).
- Operator (gdy nikt nie może się zalogować):

```bash
python -m app.passwords unlock --email osoba@firma.pl                 # zdjęcie blokady prób
python -m app.passwords reset --email osoba@firma.pl --password-file /bezpieczne/miejsce/haslo.txt
```

  Reset generuje hasło do pliku, wymusza jego zmianę przy logowaniu i kończy sesje konta.

## 2d. Archiwum dokumentów (od 0.6.0)

Oferty PDF zapisywane są przy wystawieniu. Lokalnie (Windows) – katalog `backend\documents`, objęty kopią
`app.backup`. Na serwerze – magazyn zgodny z S3 (prywatny bucket w UE, wersjonowanie obiektów – etap 6):

```bash
export STORAGE_BACKEND=s3 S3_ENDPOINT_URL=https://... S3_BUCKET=wyceny-dokumenty S3_REGION=...
export S3_ACCESS_KEY_ID=... S3_SECRET_ACCESS_KEY=...     # tylko w pliku .env na serwerze
python -m app.documents check                             # kod 0 = pliki zgodne z bazą
```

Programista: `docker run -p 8333:8333 chrislusf/seaweedfs:4.56 server -s3 -s3.config=...` (jak w CI).
Zmiana magazynu wymaga przeniesienia plików (klucze zostają te same).

## 2e. Bezpieczeństwo i RODO (od etapu 7a)

**MFA po aktualizacji.** Właściciel i Administrator po pierwszym logowaniu muszą skonfigurować aplikację
uwierzytelniającą (Google Authenticator, Microsoft Authenticator, Aegis…) i zapisać 10 kodów zapasowych – inaczej
aplikacja pokazuje tylko ekran konfiguracji. W produkcji zawsze. Lokalnie (Windows) można to wyłączyć wpisem
`MFA_ENFORCE=0` w `backend\.env` (np. instalacja testowa).

Polecenia operatora (w produkcji: `docker compose ... run --rm migrate python -m ...`):

| Sytuacja | Polecenie |
|---|---|
| Użytkownik zgubił telefon i kody (konto w kilku firmach albo brak Właściciela) – **najpierw potwierdź tożsamość** (telefon/spotkanie z Właścicielem firmy) | `python -m app.passwords mfa-reset --email ADRES` |
| Firmy po 30 dniach karencji – podgląd | `python -m app.tenants purge-due` |
| …i usunięcie (dane w bazie + pliki w magazynie; użytkownicy innych firm zostają) | `python -m app.tenants purge-due --yes` |
| Usunięcie jednej firmy bez czekania (np. na pisemne żądanie) | `python -m app.tenants purge --tenant UUID --confirm "NAZWA FIRMY"` |
| Retencja ręcznie (normalnie codziennie w kontenerze ops) – podgląd / wykonanie | `python -m app.retention --dry-run` / `python -m app.retention` |

Usuwanie firmy używa roli właściciela schematu (`MIGRATION_DATABASE_URL`) i jedynej furtki w wyzwalaczach
niezmienności (`SET LOCAL wyceny.purge = on` – rola aplikacji jej nie ma). Dane w kopiach zapasowych wygasają wraz
z retencją kopii (BACKUP_AND_RECOVERY §5).

Po wdrożeniu 7a sprawdź: `curl -sI https://DOMENA/ | grep -i content-security-policy`, brak `/docs`
(`curl -s -o /dev/null -w "%{http_code}" https://DOMENA/docs` → 200 z interfejsem, nie ze Swaggerem), cookie
`__Host-wyceny_session` po zalogowaniu.

## 3. Wariant B – serwer z Docker Compose (od etapu 6a)

Pliki: `deploy/compose.prod.yml` (Caddy 2.10 z HTTPS, aplikacja, PostgreSQL 18 + WAL-G, kopie bazowe,
strażnik kopii `ops`; zadania jednorazowe `migrate` i `restore` w profilu `tools`), `deploy/Caddyfile`,
`deploy/env.example`, `deploy/deploy.sh`. Obrazy: `ghcr.io/karolxk131/wyceny` i `.../wyceny-db`,
publikowane przez CI z `main` z tagami `X.Y.Z` i `sha-xxxxxxx`.

**Pierwsza instalacja (6b, na serwerze z Dockerem):**
1. `cd deploy && cp env.example .env && chmod 600 .env`, uzupełnij wartości (sekrety generowane na
   serwerze; `WALG_LIBSODIUM_KEY` zapisz też poza serwerem – bez niego kopii nie da się odtworzyć).
2. `docker login ghcr.io` (token tylko do odczytu pakietów).
3. `WYCENY_VERSION=0.8.0 ./deploy.sh` – skrypt wykonuje kroki z „Aktualizacji” poniżej.
4. Pierwszy właściciel i firma (pusta baza, D-07):
   `docker compose -f compose.prod.yml --env-file .env run --rm migrate python -m app.seed --generate-password`
   (hasło startowe wypisane raz; zmiana przy pierwszym logowaniu). Kolejne firmy: `python -m app.tenants`.

**Aktualizacja (`./deploy.sh` z nową wersją):**
1. Pobranie obrazów (`DEPLOY_SKIP_PULL=1` dla obrazów zbudowanych lokalnie).
2. `python -m app.migrate --check` nowym obrazem; gdy są migracje (kod 3): **kopia bazowa WAL-G teraz**
   (`pgbackup now`), potem `python -m app.migrate`.
3. Nowa wersja aplikacji (`SCHEMA_ALLOW_NEWER=0`), oczekiwanie na `/api/ready` = 200 (`READY_TIMEOUT`),
   test dymny, sprawdzenie, że wszystkie usługi działają.
4. Przy błędzie: automatyczny powrót do poprzedniego obrazu. Jeśli migracja już się wykonała, stara
   wersja startuje z `SCHEMA_ALLOW_NEWER=1` (migracje są wstecznie zgodne, §1). Gdy migracja uszkodziła
   dane: PITR do chwili sprzed kroku 2 (BACKUP_AND_RECOVERY §4).

Sprawdzone w CI (job `deploy-e2e`, `deploy/ci/e2e.sh`): pierwsze wdrożenie, test dymny przez Caddy,
odtworzenie do punktu w czasie, aktualizacja do nowej wersji i automatyczne wycofanie celowo
zepsutego obrazu.

Produkcja startuje z **pustą** bazą PostgreSQL (D-07 b, MIGRATION_PLAN §0). `app.seed` w produkcji
odmawia `--demo`, adresów `example.com` i stałego hasła.

**Środowisko programisty:** zależności testowe w `backend/requirements-dev.txt`
(`pip install -r requirements-dev.txt`); obraz produkcyjny instaluje tylko `requirements.txt`.

## 4. GitHub i wydania

Stan (sprawdzony 2026-12-05): repozytorium `karolxK131/wyceny` prywatne; `.env`, `*.db`, `backups/`,
`pierwsze-logowanie.txt` w `.gitignore`, żaden taki plik nie jest śledzony; w historii brak sekretów
(skan wzorców kluczy, tokenów i haseł – jedyne trafienie to znany, publiczny klucz z dawnego
`start.bat`, celowo odrzucany przez konfigurację i opisany w audycie). CI (GitHub Actions) na każdej
gałęzi: pytest, migracje + `alembic check`, pip-audit, Vitest, oxlint, build, npm audit.

**Ochrona `main`:** GitHub odmawia jej dla repozytorium prywatnego na darmowym planie („Upgrade to
GitHub Pro”). Rekomendacja: GitHub Pro (ok. 4 USD/mies.), następnie reguła dla `main`:
- wymagany pull request (bez bezpośrednich pushy, także dla administratora),
- wymagane zielone testy: joby `backend` i `frontend`, gałąź aktualna względem `main`,
- zakaz force-push i usuwania gałęzi, liniowa historia (squash/rebase),
- 1 zatwierdzenie (Karol) przed scaleniem zmian z etapów.

**Decyzja Karola (2026-12-05): bez GitHub Pro.** Zamiast technicznej ochrony obowiązuje ręczna
dyscyplina `main`:
- żadnych bezpośrednich commitów ani pushy do `main` – praca wyłącznie na gałęziach (`etap-N`, poprawki
  `fix-...`);
- scalenie do `main` tylko po pisemnej akceptacji etapu przez Karola i przy zielonym CI (`backend`,
  `frontend`) na ostatnim commicie gałęzi;
- scalenie przez pull request (ślad w GitHubie), bez force-push i bez przepisywania historii `main`;
- po scaleniu: sprawdzenie CI na `main`, tag wersji (nadaje Karol), paczka lokalna;
- kontrola: po każdym etapie porównanie `git log main` z listą zaakceptowanych scaleń; commit spoza
  tej listy = incydent do wyjaśnienia i ewentualnego `git revert`.

**Wydania i wycofanie kodu:** każde zaakceptowane scalenie do `main` = wersja z tagiem (`v0.2.0` po
etapie 1) i paczką lokalną. Wycofanie: `git revert` commitu scalającego (bez przepisywania historii)
albo wdrożenie poprzedniego tagu + przywrócenie kopii bazy, jeśli nowa wersja wykonała migrację.
Uwaga: wysyłanie tagów z tej sesji jest blokowane przez proxy – tag nada Karol w GitHubie (Releases)
albo kolejna sesja z odpowiednimi uprawnieniami. Stan 0.1.0 = commit `47f0388` na `main`.

## 5. Czego brakuje do produkcji

| Element | Zadanie |
|---|---|
| Obraz Docker aplikacji, Caddy z HTTPS | gotowe w 6a (E6-01); serwer, domena, ocena TLS – E6-02 (6b) |
| PostgreSQL z PITR (WAL), test odtworzenia | gotowe i przetestowane w CI (E6-03a); ćwiczenie na prawdziwych kopiach – E6-03b |
| Logi, monitoring, alerty | logi JSON, `/api/ready`, Sentry (opcjonalnie) w 6a; alerty i Sentry UE – E6-04b |
| Staging | E6-05b |
| Limit prób logowania, sesje po stronie serwera | zrobione w 4a (E4-01, E4-03a) |
| Wysyłka e-maili (EmailLabs), domena z SPF/DKIM/DMARC | E4-08 (4b) |
| Wdrażanie firm (onboarding) | E3, E4-02 |
