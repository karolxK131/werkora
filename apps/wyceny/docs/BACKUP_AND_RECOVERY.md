# BACKUP_AND_RECOVERY – kopie zapasowe i odtwarzanie

Stan: etap 6a (2026-12-06). §1–2 – instalacja lokalna (SQLite). §3 – wymagania dla produkcyjnego
PostgreSQL (D-08); §4 – jak są zrealizowane od 6a (WAL-G) i procedura odtworzenia; ćwiczenie na serwerze – 6b.

## 1. SQLite (instalacja lokalna) – mechanizm

`python -m app.backup` (z katalogu `backend`):

| Polecenie | Działanie |
|---|---|
| `create [--reason X]` | spójna kopia przez API kopii SQLite (działa także przy uruchomionej aplikacji), `PRAGMA integrity_check`, manifest `.json`: SHA-256, wersja schematu, liczby wierszy wszystkich tabel, sumy netto/brutto każdego projektu |
| `verify PLIK` | SHA-256 = manifest, integralność, zgodność schematu/liczb wierszy/sum z manifestem |
| `restore PLIK --yes` | najpierw `verify`; kopia bezpieczeństwa bieżącej bazy („przed-odtworzeniem”); podmiana pliku; porównanie odtworzonej bazy z manifestem |
| `list` | lista kopii z liczbą projektów i informacją o manifeście |

Automatycznie: `start.bat` robi kopię przy każdym starcie (przed migracjami). Rotacja usuwa tylko
najstarsze kopie `start` ponad `BACKUP_KEEP` (domyślnie 30); kopie ręczne, „przed-migracja”
i „przed-odtworzeniem” nie są usuwane automatycznie.

**Dokumenty (od 0.6.0, etap 5a):** `create` kopiuje też pliki ofert wskazane w tabeli `documents` do
`backups\documents` (pliki są niezmienne – kolejne kopie dopisują tylko nowe); manifest zawiera SHA-256
każdego pliku, a brakujące w magazynie są wypisane (`documents_missing`), nie ukryte. `verify` sprawdza
pliki, `restore` przywraca brakujące lub uszkodzone (uszkodzony zostaje obok jako `.uszkodzony`).
Spójność magazynu: `python -m app.documents check`. Przy przenoszeniu kopii na inny nośnik kopiuj
także katalog `backups\documents`.

Ograniczenie: kopie leżą na tym samym dysku (`backend\backups`). Zalecenie dla instalacji lokalnej:
raz w tygodniu skopiować najnowszy plik `.db` + `.json` na inny nośnik lub do chmury.

## 2. Ćwiczenie odtworzenia – wynik (2026-12-05)

Skrypt: `docs/audit/backup_restore_drill.py` (do powtarzania, np. raz w miesiącu i po każdej
aktualizacji). Baza testowa: baza utworzona kodem 0.1.0 z danymi DEMO, zaktualizowana migracjami
etapu 1, z jedną ofertą PDF.

| Krok | Wynik |
|---|---|
| 1. Kopia | OK – `wyceny-20261205-151055-cwiczenie.db`, 1 projekt, schemat `c87f11fb4c82` |
| 2. Weryfikacja integralności | OK – SHA-256, `integrity_check`, liczby wierszy i sumy zgodne z manifestem |
| 3. Odtworzenie w osobnej lokalizacji | OK – osobny katalog, baza źródłowa nienaruszona |
| 4. Aplikacja na odtworzonej bazie (`SCHEMA_CHECK=strict`) | OK – `/api/health`: `{"ok":true,"db":true,"schema":"current"}` |
| 5a. Logowanie | OK |
| 5b. Lista projektów | OK – 1 projekt |
| 5c. Kosztorysy: przeliczenie silnikiem = zapisane sumy | OK – wszystkie zgodne (27 725,08 PLN netto) |
| 5d. Eksport XLSX | OK – 18 444 B |
| 5e. Ponowne pobranie oferty PDF | OK – 49 505 B |

Testy automatyczne tego samego mechanizmu: `tests/test_backup.py` (kopia → zniszczenie danych →
odtworzenie = identyczny stan; uszkodzona kopia, brak manifestu, rotacja), `tests/test_upgrade.py`
(kopia sprzed migracji przywraca stan 0.1.0), `tests/test_migrate.py`.

Nie wykonano jeszcze: ćwiczenia na Windows i na prawdziwej bazie Karola (czeka na jego test
`start.bat`).

## 3. PostgreSQL – wymagania PITR/WAL (D-08: RPO ≤ 15 min, RTO ≤ 4 h)

### 3.1 RPO ≤ 15 minut
- Ciągła archiwizacja WAL (`archive_mode=on`) narzędziem pgBackRest albo WAL-G do magazynu S3
  w UE, **u innego dostawcy lub w innym regionie** niż serwer bazy.
- `archive_timeout = 60 s` – nawet przy małym ruchu WAL trafia do archiwum co minutę.
- Alarm, gdy ostatni zarchiwizowany WAL jest starszy niż 5 minut albo `pg_stat_archiver` ma błędy.
- Opcjonalnie (po pilotażu): replika strumieniowa w innej strefie – skraca RTO, nie zastępuje PITR.

### 3.2 RTO ≤ 4 godziny
- Kopia bazowa pełna co tydzień + różnicowa codziennie; okno PITR co najmniej 14 dni, retencja 30 dni.
- Instrukcja odtworzenia (runbook) z poleceniami, nazwami zasobów i osobami; cel wewnętrzny: odtworzenie
  w ≤ 2 h, żeby zostało 2 h zapasu na diagnozę i przełączenie.
- Infrastruktura jako kod (Docker Compose + skrypt), żeby nowy serwer powstał w < 1 h.

### 3.3 Weryfikacja i testy odtworzenia
- `data_checksums` włączone przy inicjalizacji klastra; `pgbackrest verify` po każdej kopii bazowej.
- Automatyczny test odtworzenia co tydzień na serwerze testowym: PITR do losowego punktu z ostatnich
  24 h → `python -m app.migrate --check` → kontrole: liczby wierszy, sumy projektów per firma,
  przeliczenie silnikiem próbki projektów = zapisane sumy (ten sam zestaw co §2). Wynik i **zmierzony
  czas** zapisywane; przekroczenie 2 h = alarm.
- Ręczne ćwiczenie pełnej awarii raz na kwartał (nowy serwer od zera).

### 3.4 Bezpieczeństwo kopii
- Szyfrowanie repozytorium kopii (pgBackRest `repo-cipher-type`), klucz poza serwerem bazy.
- Osobne poświadczenia tylko do zapisu kopii; usuwanie kopii tylko przez retencję; blokada obiektów
  (object lock) na magazynie, jeśli dostawca ją oferuje.
- Dane w UE (RODO); umowa powierzenia z dostawcą magazynu.

### 3.5 Kopie logiczne
- Codzienny `pg_dump` (format custom) z retencją 14 dni – do odtworzenia pojedynczej firmy
  i wglądu; nie zastępuje PITR. Procedura odtworzenia jednej firmy w modelu wielofirmowym – etap 3.

### 3.6 Przed każdą migracją produkcyjną
- Potwierdzenie działania archiwizacji WAL i znacznik czasu „sprzed migracji” w dzienniku wdrożenia
  (punkt docelowy PITR, DEPLOYMENT_GUIDE §3).

## 4. Realizacja od etapu 6a (WAL-G) i procedura odtworzenia

**Elementy** (`deploy/compose.prod.yml`, obraz `deploy/postgres`):

| Wymaganie (§3) | Realizacja | Stan |
|---|---|---|
| archiwizacja WAL do S3 innego dostawcy | `archive_command = wal-g wal-push`, magazyn kopii z blokadą obiektów (I-2) | 6a ✓ (test w CI) |
| `archive_timeout = 60 s` | `ARCHIVE_TIMEOUT` (domyślnie 60) | 6a ✓ |
| alarm: WAL zalega / błędy archiwizacji | `python -m app.ops` (usługa `ops`): błąd → log + Sentry; brak sygnału `OPS_HEARTBEAT_URL` → alert u dostawcy monitoringu | 6a ✓ (logika), powiadomienia – 6b |
| kopie pełne, okno 14 dni | `wyceny-backup.sh` (usługa `pgbackup`): codziennie o `BACKUP_HOUR_UTC`, retencja `BACKUP_RETAIN_FULL=14`; kopia także przed każdą migracją (`deploy.sh`) | 6a ✓ (codziennie pełna zamiast tygodniowej + różnicowych – przy małej bazie prościej) |
| szyfrowanie, klucz poza serwerem | `WALG_LIBSODIUM_KEY` (szyfrowanie przed wysłaniem); klucz przechowujesz także w menedżerze haseł | 6a ✓ |
| sumy kontrolne stron | PostgreSQL 18 włącza `data_checksums` domyślnie przy inicjalizacji | ✓ |
| pliki ofert | `python -m app.ops` co godzinę kopiuje brakujące pliki do magazynu kopii (`MIRROR_S3_*`), nigdy nie nadpisuje | 6a ✓ |
| automatyczny test odtworzenia z pomiarem | CI (`deploy/ci/e2e.sh`) przy każdym wypchnięciu; na serwerze – ćwiczenie i harmonogram w 6b | 6a ✓ (CI), 6b |
| codzienny `pg_dump` | nie zrobione – do decyzji w 6b (PITR pokrywa odtworzenie całości) | – |

**Odtworzenie do punktu w czasie** (baza uszkodzona, błędna migracja, utrata serwera – na nowym serwerze
najpierw katalog `deploy/` z `.env` i kluczem szyfrowania):

```bash
cd deploy
docker compose -f compose.prod.yml stop app ops pgbackup db
docker compose -f compose.prod.yml rm -f db pgbackup
docker volume rm wyceny_pgdata                     # tylko gdy wolumen jest uszkodzony lub to nowy serwer
docker compose -f compose.prod.yml run --rm -e TARGET_TIME='2026-12-06 01:23:45+01' restore
docker compose -f compose.prod.yml up -d db       # odtwarza WAL do celu i przechodzi w tryb normalny
docker compose -f compose.prod.yml exec db psql -U wyceny -c "SELECT pg_is_in_recovery()"   # f = gotowe
docker compose -f compose.prod.yml exec db psql -U wyceny -c "ALTER SYSTEM RESET recovery_target_time" \
  -c "ALTER SYSTEM RESET recovery_target_action"
docker compose -f compose.prod.yml up -d app ops pgbackup caddy
docker compose -f compose.prod.yml exec app python -m app.documents check
```

Bez `TARGET_TIME` – do ostatniego zarchiwizowanego WAL. Po odtworzeniu `app.documents check` może pokazać
„pliki bez wiersza” – to oferty wystawione po punkcie odtworzenia (plik jest w magazynie, wiersza w bazie
już nie ma); nie są niebezpieczne, przeglądasz je przed ewentualnym usunięciem.

**Wynik w teście (CI i lokalnie, 2026-12-06):** dwa projekty z ofertami przed punktem T, jeden po T →
skasowany wolumen bazy → odtworzenie do T w **ok. 20 s** (baza testowa); oba projekty sprzed T są, SHA-256
ofert zgodne z wystawionymi, projektu po T brak; aplikacja działa i przyjmuje nowe dane. Na serwerze z
prawdziwą bazą czas zmierzymy w 6b (cel ≤ 4 h, wewnętrznie ≤ 2 h).


## 5. Usuwanie danych a kopie zapasowe (od etapu 7a)

Usunięcie firmy (`python -m app.tenants purge-due`), anonimizacja klienta i retencja zmieniają **bazę i magazyn
dokumentów**, ale nie kopie, które już powstały:

| Gdzie | Kiedy dane znikają |
|---|---|
| baza i magazyn dokumentów | od razu po usunięciu / anonimizacji |
| kopie pełne i WAL (WAL-G) | po wypadnięciu z okna `BACKUP_RETAIN_FULL` (14 kopii pełnych ≈ 14 dni) i po upływie blokady obiektów ustawionej w magazynie (6b – ustawić nie dłużej niż ~21 dni, żeby łączny czas nie przekroczył 35 dni) |
| kopia dokumentów (`app.documents mirror`) | lustro nie usuwa plików (ochrona przed błędem) – po usunięciu firmy operator usuwa prefiks firmy z magazynu kopii: `aws s3 rm --recursive s3://BUCKET/documents/<tenant_id>/` (6b: dopisać do `purge-due`, gdy będzie znany dostawca) |

**Odtworzenie kopii sprzed usunięcia przywraca usunięte dane.** Po każdym odtworzeniu (awaria, PITR) operator:
1. ustala operacje wykonane po punkcie kopii – `audit_log` w odtworzonej bazie ich nie ma, więc źródłem są logi
   poza bazą: dziennik operatora (wyjście `purge`/`purge-due`) i log aplikacji JSON (żądania
   `POST /api/clients/{id}/anonymize`, `POST /api/tenant/deletion`, `POST /api/auth/account/delete` z czasem; identyfikator klienta jest w ścieżce, firmy
   i konta trzeba ustalić z właścicielami – log żądań nie zapisuje użytkownika),
2. ponawia `purge --tenant ...` dla tych firm, anonimizację tych klientów i usunięcie tych kont,
3. zapisuje to w rejestrze (PROCEDURA_INCYDENTU.md §5, jeśli odtworzenie wynikało z incydentu).

Opis dla firm: docs/legal/UMOWA_POWIERZENIA_PROJEKT.md § 9.
