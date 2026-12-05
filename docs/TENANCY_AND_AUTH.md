# TENANCY_AND_AUTH – model firm, autoryzacja i izolacja danych

Stan na etap 3 (gałąź `etap-3`, 2026-12-05). Dokument opisuje kod – przy zmianie kodu zmień też ten plik.

## 1. Pojęcia

| Pojęcie | Gdzie | Uwagi |
|---|---|---|
| Firma (tenant) | `tenants` (UUID, nazwa, status) | jedna instalacja = wiele firm |
| Konto | `users` (globalne: e-mail, hasło, `token_version`) | jedno konto może należeć do kilku firm |
| Członkostwo | `tenant_members` (firma, konto, rola, aktywne) | unikalne (firma, konto) |
| Rola w firmie | `owner`, `admin`, `estimator`, `employee` | mapowanie na uprawnienia tras niżej |
| Dane firmy | 21 tabel z `tenant_id` (`TenantMixin`) + `audit_log` | `tenant_id NOT NULL` (poza dziennikiem) |
| Tabele globalne | `users`, `tenants`, `tenant_members`, `markets`, `alembic_version`, `migration_runs` | bez RLS – patrz §5 |

Uprawnienia tras (zgodność z kodem 0.1–0.3): `owner`/`admin` → poziom `admin`, `estimator` → `estimator`,
`employee` → `viewer` (podgląd; pełna specyfikacja roli Employee bez kosztów – etap 4,
`EMPLOYEE_ROLE_SECURITY_SPEC.md`). Rola `owner` nie może zostać obniżona przez API.

## 2. Przepływ żądania

1. `POST /api/auth/login` – sprawdza hasło konta; token JWT zawiera `sub` (konto), `ver`
   (`token_version`) i `tid` (domyślna firma: pierwsza aktywna). Logowanie nie wymaga firmy.
2. Każde żądanie (`app.auth.current_user`): weryfikacja tokenu i `token_version` (zmiana hasła unieważnia
   sesje), potem **członkostwo w `tid` sprawdzane w bazie przy każdym żądaniu** – odebrane członkostwo
   działa od następnego żądania. Następnie `set_tenant(db, tid)`.
3. Bez firmy działają tylko trasy z `TENANTLESS_PATHS` (zmiana hasła, wybór firmy).
4. `POST /api/session/tenant` – nowy token dla innej firmy, tylko gdy konto jest jej aktywnym członkiem
   (inaczej 403/404). Frontend czyści wtedy całą pamięć podręczną zapytań.

## 3. Warstwa 1 – aplikacja (`app/tenancy.py`, SQLite i PostgreSQL)

- Każde zapytanie ORM o dane firmy dostaje `tenant_id = aktywna firma` (`with_loader_criteria`) – także
  `db.get`, relacje, zliczenia i `select_from(Model)`.
- Zapytanie o dane firmy bez wybranej firmy → `TenantContextError` (nie: dane wszystkich firm).
- **Zapytania Core** (`table.select()`, `select(Model.__table__)`) o tabele firm są zabronione w kontekście
  firmy – nie dostają filtra. (Tak powstał wyciek w eksporcie JSON, naprawiony w 3b.)
- Zapis: nowe obiekty dostają `tenant_id` aktywnej firmy; zapis obiektu innej firmy → błąd.
- Odwołania z treści żądania (`client_id`, `category_id`, `parent_id`, `responsible_id`, materiały i normy
  w kalkulatorach, listy `item_ids`/`ids`) są sprawdzane w aktywnej firmie (`util.check_ref`,
  `_require_subset`, `_require_member`) – obiekt innej firmy = 404, nie cichy zapis klucza obcego.
- `use_tenant(db, id)` – świadomy kontekst w skryptach; zmiany z bloku są zapisywane (flush) przed
  powrotem poprzedniego kontekstu. `all_tenants(db)` – bez filtra, tylko narzędzia operatora.

## 4. Warstwa 2 – PostgreSQL Row-Level Security (etap 3b)

- Migracja `f3b4c5d6e7a8`: na każdej tabeli firmy `ENABLE` + `FORCE ROW LEVEL SECURITY` i polityka
  `tenant_isolation`: `tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid`
  (USING i WITH CHECK). `audit_log`: `tenant_id IS NOT DISTINCT FROM <ustawienie>` – zdarzenia konta bez
  firmy są widoczne tylko w kontekście bez firmy.
- Aplikacja ustawia `set_config('app.tenant_id', <firma>, true)` (lokalnie dla transakcji) na początku
  każdej transakcji i przy każdej zmianie firmy w trakcie (`after_begin`, `set_tenant`). Po zakończeniu
  transakcji ustawienie znika – połączenie z puli nie „pamięta” poprzedniej firmy.
- Brak ustawienia = **0 wierszy**. Tryb `all_tenants` pod rolą aplikacji też widzi 0 wierszy firm.
- RLS działa niezależnie od filtra ORM: test `test_rls_alone_isolates_when_orm_filter_is_switched_off`
  wyłącza filtr aplikacji i sprawdza wszystkie trasy GET – baza nadal nie wydaje danych innej firmy.
- SQLite (instalacja lokalna, jedna firma) nie ma RLS – tam działa tylko warstwa 1.

## 5. Role bazy (`app/db_roles.py`)

| Rola | Adres | Atrybuty | Do czego |
|---|---|---|---|
| właściciel schematu, np. `wyceny_owner` | `MIGRATION_DATABASE_URL` | właściciel tabel; NOSUPERUSER w produkcji | `python -m app.migrate`, narzędzia operatora |
| `wyceny_app` | `DATABASE_URL` | LOGIN NOSUPERUSER **NOBYPASSRLS** NOCREATEDB NOCREATEROLE; tylko SELECT/INSERT/UPDATE/DELETE i sekwencje; `alembic_version` tylko odczyt; bez dostępu do `migration_runs` | serwer API |

```bash
python -m app.migrate                                   # rolą właściciela (MIGRATION_DATABASE_URL)
python -m app.db_roles provision --password-file /etc/wyceny/app-db-password   # hasło poza repozytorium
python -m app.db_roles check                            # rola z DATABASE_URL + RLS; kod 0 = OK, 2 = problem
```

`provision` jest idempotentne i ustawia domyślne uprawnienia dla przyszłych tabel właściciela.
Kontrola przy starcie (`RLS_CHECK`): w produkcji zawsze `strict` – aplikacja **nie wystartuje**, gdy
łączy się rolą SUPERUSER/BYPASSRLS albo któraś tabela firmy nie ma RLS + FORCE + polityki. Lokalnie
domyślnie `warn` (ostrzeżenie w logu).

Tabele globalne bez RLS (świadomie): `users` (logowanie przed wyborem firmy; listy użytkowników idą przez
członkostwa aktywnej firmy), `tenants`, `tenant_members` (sprawdzanie członkostwa przy każdym żądaniu),
`markets` (słownik). Dostęp do nich ma tylko kod aplikacji z jawnymi warunkami firmy.

## 6. Eksport JSON (`GET /api/admin/backup`)

Tylko dane aktywnej firmy: tabele firmy (przez ORM, filtr + RLS), z tabel globalnych tylko ta firma,
jej członkostwa i konta jej członków bez skrótów haseł (format `wyceny-backup-2`). To nie jest kopia
zapasowa bazy – kopie robi operator (BACKUP_AND_RECOVERY.md).

## 7. Testy

| Plik | Co sprawdza |
|---|---|
| `test_tenancy.py` | izolacja w API, przełączanie, odebranie członkostwa, biblioteka startowa, te same kody w dwóch firmach |
| `test_rls.py` | (PostgreSQL) RLS + FORCE na 22 tabelach, 0 wierszy bez kontekstu, zapis do innej firmy odrzucony przez bazę, ustawienie lokalne dla transakcji, rola aplikacji nie zmieni schematu ani nie wyłączy RLS, dziennik, kontrola przy starcie, downgrade/upgrade |
| `test_isolation_routes.py` | generowane z OpenAPI: identyfikatory innej firmy w ścieżce (wszystkie trasy) → 404; w treści żądania → 404/422; listy i eksporty (CSV, XLSX, JSON, dziennik) bez danych innej firmy; suma kontrolna danych firmy A bez zmian; nowa trasa lub pole odwołania bez opisu w teście = błąd |

CI uruchamia cały zestaw w trzech wariantach: SQLite, PostgreSQL 18 (rola właściciela, schemat z modeli)
oraz **PostgreSQL 18 z RLS** – schemat z migracji, testy rolą `wyceny_app` bez BYPASSRLS, na końcu
`python -m app.db_roles check`.

## 8. Czego jeszcze nie ma (kolejne etapy)

- rejestracja firm, zaproszenia e-mail, reset hasła przez e-mail, 2FA – etap 4;
- rola Employee bez kosztów (ukrycie w API, nie tylko w interfejsie) – etap 4;
- panel operatora SaaS (zawieszanie firm przez interfejs) – etap 8; już teraz firma ze statusem innym niż
  `active` nie jest dostępna dla członków (członkostwa liczone tylko dla firm aktywnych).
