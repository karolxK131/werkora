# TENANCY_AND_AUTH – model firm, autoryzacja i izolacja danych

Stan na etap 4a (gałąź `etap-4`, 2026-12-05). Dokument opisuje kod – przy zmianie kodu zmień też ten plik.

## 1. Pojęcia

| Pojęcie | Gdzie | Uwagi |
|---|---|---|
| Firma (tenant) | `tenants` (UUID, nazwa, status) | jedna instalacja = wiele firm |
| Konto | `users` (globalne: e-mail, hasło, `token_version`) | jedno konto może należeć do kilku firm |
| Członkostwo | `tenant_members` (firma, konto, rola, aktywne) | unikalne (firma, konto) |
| Rola w firmie | `owner`, `admin`, `estimator`, `employee` | mapowanie na uprawnienia tras niżej |
| Dane firmy | 22 tabele z `tenant_id` (`TenantMixin`, od 0.6.0 także `documents`) + `audit_log` | `tenant_id NOT NULL` (poza dziennikiem) |
| Tabele globalne | `users`, `tenants`, `tenant_members`, `markets`, `alembic_version`, `migration_runs`, `user_sessions`, `login_attempts` | bez RLS – patrz §5; sesje i próby logowania nie trafiają do eksportu JSON |

Uprawnienia ról (etap 4a, jedno miejsce: `app/permissions.py`, trasy deklarują `require(perm)`):

| Uprawnienie | owner | admin | estimator | employee |
|---|---|---|---|---|
| `view` – podgląd | ✓ | ✓ | ✓ | ✓, ale tylko trasy z `EMPLOYEE_ROUTES` |
| `costs` – koszty, ceny zakupu, stawki, narzuty, marże | ✓ | ✓ | ✓ | – |
| `edit` – zmiany projektów i biblioteki | ✓ | ✓ | ✓ | – |
| `manage` – ustawienia firmy, użytkownicy, dziennik, eksport | ✓ | ✓ | – | – |
| `owner` – przekazanie firmy | ✓ | – | – | – |

**Employee (D-03 a, `EMPLOYEE_ROLE_SECURITY_SPEC.md`) – domyślna odmowa:** każda trasa spoza
`EMPLOYEE_ROUTES` (także nowa, dopisana w przyszłości) zwraca 403, zanim wykona się kod trasy. Odpowiedź
JSON trasy z listy przechodzi przez listę dozwolonych pól (allowlist, middleware `employee_view`) – pole
spoza listy nie trafia do przeglądarki; odpowiedź nie-JSON trasy z listą pól = 403. Pracownik widzi
projekt, klienta, ilości, roboczogodziny, ceny sprzedaży, netto/VAT/brutto; nie widzi cen zakupu,
kosztów, stawek, narzutów, marż, dostawców, eksportu XLSX, porównań ani wersji. Interfejs pokazuje mu
osobny podgląd projektu – to wygoda, ochroną jest serwer.

Rola `owner` zmienia się tylko przez `POST /api/tenant/transfer-owner` (dokładnie jeden właściciel;
dotychczasowy zostaje administratorem). Właściciela nie można dezaktywować ani usunąć z firmy.
API użytkowników przyjmuje nadal nazwy `admin|estimator|viewer` (`viewer` = employee); odpowiedź ma
`tenant_role` (rola w firmie) i `role` (poziom zgodny wstecz).

## 2. Przepływ żądania

1. `POST /api/auth/login` – limit prób (5/min na konto, 20/min na adres IP; tabela `login_attempts`
   z kluczami HMAC zamiast adresów – działa przy kilku procesach), potem hasło. Sukces tworzy **sesję po
   stronie serwera** (`user_sessions`: skrót SHA-256 tokenu, konto, aktywna firma, `token_version`,
   wygaśnięcie, ostatnia aktywność) i ustawia cookie `wyceny_session` (`HttpOnly`, `SameSite=Lax`,
   `Secure` w produkcji) oraz `wyceny_csrf` (czytelne dla skryptu strony). Token nie trafia do
   `localStorage`; w treści odpowiedzi jest tylko przy `APP_ENV=test`.
2. Każde żądanie (`app.auth.current_session` → `current_user`): sesja istnieje i nie wygasła; zapis
   (POST/PUT/PATCH/DELETE) z cookie wymaga nagłówka `X-CSRF-Token` równego tokenowi sesji (double-submit),
   inaczej 403; nagłówek `Authorization: Bearer` (narzędzia, testy) nie wymaga CSRF. Potem `token_version`
   (zmiana hasła kończy wszystkie sesje) i **członkostwo w firmie sesji sprawdzane w bazie przy każdym
   żądaniu**; dla employee – brama `EMPLOYEE_ROUTES`. Następnie `set_tenant(db, tid)`.
3. Bez firmy działają tylko trasy z `TENANTLESS_PATHS` (zmiana hasła, wybór firmy, wylogowanie).
4. `POST /api/session/tenant` – zmienia firmę w bieżącej sesji, tylko gdy konto jest jej aktywnym
   członkiem (inaczej 403/404). Frontend czyści wtedy całą pamięć podręczną zapytań.
5. `POST /api/auth/logout` usuwa sesję; `POST /api/auth/logout-all` – wszystkie sesje konta. Zmiana roli,
   dezaktywacja i odebranie członkostwa (`DELETE /api/auth/users/{id}`) usuwają sesje tej osoby w danej
   firmie. Operator: `python -m app.passwords reset --email … | unlock --email …`.
6. Hasła: min. 12 znaków, bez znanych domyślnych i popularnych (`app/data/common_passwords.txt` – lista
   podstawowa, nie pełna baza wycieków), nie sama część adresu e-mail, nie same cyfry lub litery.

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
- Etap 5: tabele `documents`, `assembly_versions`, `settings_changes` mają RLS + FORCE w swoich migracjach
  (`test_rls` liczy 25 tabel). Niezależnie od RLS dane archiwalne są niezmienne: wyzwalacze
  `wyceny_immutable()` (PostgreSQL) i `RAISE(ABORT, 'wyceny: …')` (SQLite) odrzucają `UPDATE`/`DELETE`
  dokumentów, zatwierdzonych wersji, wersji zestawów i historii ustawień – także pod rolą właściciela schematu.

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
| `test_rls.py` | (PostgreSQL) RLS + FORCE na 23 tabelach, 0 wierszy bez kontekstu, zapis do innej firmy odrzucony przez bazę, ustawienie lokalne dla transakcji, rola aplikacji nie zmieni schematu ani nie wyłączy RLS, dziennik, kontrola przy starcie, downgrade/upgrade |
| `test_permissions.py` | macierz trasa × rola (374 przypadki, z listy tras aplikacji): employee – trasa spoza listy = 403, odpowiedź bez pól z `FORBIDDEN_KEYS`; estimator/admin/owner – 403 dokładnie tam, gdzie wymaga tego uprawnienie |
| `test_sessions.py`, `test_members.py`, `test_passwords.py` | cookie i CSRF, wylogowanie, wygaśnięcie, zmiana hasła; członkowie, przekazanie firmy, ochrona właściciela; limit prób, polityka haseł |
| `test_isolation_routes.py` | generowane z OpenAPI: identyfikatory innej firmy w ścieżce (wszystkie trasy) → 404; w treści żądania → 404/422; listy i eksporty (CSV, XLSX, JSON, dziennik) bez danych innej firmy; suma kontrolna danych firmy A bez zmian; nowa trasa lub pole odwołania bez opisu w teście = błąd |

CI uruchamia cały zestaw w trzech wariantach: SQLite, PostgreSQL 18 (rola właściciela, schemat z modeli)
oraz **PostgreSQL 18 z RLS** – schemat z migracji, testy rolą `wyceny_app` bez BYPASSRLS, na końcu
`python -m app.db_roles check`.

## 8. Czego jeszcze nie ma (kolejne etapy)

- rejestracja firm, zaproszenia e-mail, reset hasła przez e-mail – etap 4b (po dostawcy e-maili i domenie);
- 2FA – etap 7;
- panel operatora SaaS (zawieszanie firm przez interfejs) – etap 8; już teraz firma ze statusem innym niż
  `active` nie jest dostępna dla członków (członkostwa liczone tylko dla firm aktywnych).
