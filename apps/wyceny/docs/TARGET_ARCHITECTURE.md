# TARGET_ARCHITECTURE – architektura docelowa SaaS

Stan: **propozycja** do akceptacji (2026-12-05). Uzasadnienia decyzji: TECHNICAL_DECISIONS.md. Kolejność dojścia: MIGRATION_PLAN.md i PRODUCT_ROADMAP.md.

Zasada: **ewolucja obecnego kodu**, nie nowa aplikacja. Zostają FastAPI, SQLAlchemy, Alembic, React + TS, Mantine, silnik w `engine/` i jego testy.

## 1. Widok ogólny

```
                    Internet (HTTPS)
                          │
              ┌───────────▼───────────┐
              │ Reverse proxy (Caddy) │  TLS (Let's Encrypt), HSTS, limity rozmiaru,
              └───────────┬───────────┘  nagłówki bezpieczeństwa
                          │
        ┌─────────────────▼──────────────────┐
        │  Aplikacja (kontener)              │  FastAPI + zbudowany frontend
        │  modularny monolit:                │  2+ procesy uvicorn (gunicorn workers)
        │   identity  (konta, sesje, MFA*)   │
        │   tenancy   (firmy, członkostwa,   │
        │              zaproszenia, role)    │
        │   catalog   (materiały, ceny,      │
        │              normy, zestawy)       │
        │   estimating(projekty, pozycje,    │
        │              wersje, silnik)       │
        │   documents (oferty PDF, XLSX,     │
        │              logo → S3)            │
        │   billing   (plany, subskrypcje,   │
        │              webhooki)             │
        │   admin     (panel operatora SaaS) │
        └──────┬───────────────┬─────────────┘
               │               │
   ┌───────────▼──────┐  ┌─────▼────────────────┐
   │ PostgreSQL 16+   │  │ Object storage (S3,  │
   │ RLS per tenant   │  │ UE), bucket prywatny │
   │ rola app NOBYPASS│  │ prefiks tenants/{id}/│
   └───────────┬──────┘  └─────┬────────────────┘
               │               │
        kopie: pgBackRest/wal-g → osobny bucket S3 (inny region/dostawca)

 Obok: monitoring błędów (Sentry EU lub GlitchTip), monitoring dostępności,
 logi JSON (stdout → zbieranie), CI/CD (GitHub Actions) → staging → production
 * MFA opcjonalnie w późniejszym etapie
```

Uzasadnienie modularnego monolitu i braku Kubernetes: ADR-002.

## 2. Model danych firm (multi-tenancy)

**Podejście:** jedna baza, wspólny schemat, kolumna `tenant_id` w każdej tabeli danych firmy, PostgreSQL Row-Level Security jako druga warstwa izolacji (ADR-003).

### 2.1 Tabele z master promptu a obecne tabele

Rekomendacja: **nie zmieniać nazw istniejących tabel** (mniej ryzyka migracji, mniej zmian w kodzie), tylko dodać nowe i kolumnę `tenant_id`. Decyzja D-05.

| Tabela z promptu | Obecnie | Działanie |
|---|---|---|
| tenants | – | nowa |
| users | `users` | zostaje globalna (konto osoby), usunięcie kolumny `role` po migracji do członkostw |
| tenant_members | – | nowa: `(tenant_id, user_id, role, status, invited_by, joined_at)` |
| invitations | – | nowa: e-mail, rola, token (hash), wygaśnięcie, status |
| roles | `users.role` (tekst) | role jako stała lista w kodzie (`owner`, `admin`, `estimator`, `employee`) + tabela uprawnień tylko jeśli potrzebne role własne (ADR-007) |
| subscriptions | – | nowa (+ `plans`, `billing_events`) – etap 8 |
| projects | `projects` | + `tenant_id` |
| customers | `clients` | + `tenant_id` (nazwa bez zmian) |
| estimates | `projects` (projekt = kosztorys) | decyzja D-04: na start bez osobnej tabeli |
| estimate_items | `estimate_items` + `item_components` | + `tenant_id` |
| estimate_versions | `project_versions` | + `tenant_id`, + status zatwierdzenia |
| materials | `materials` (+ kategorie, producenci) | + `tenant_id` |
| suppliers | `suppliers` | + `tenant_id` |
| assemblies | `assemblies` (+ 3 tabele składu) | + `tenant_id`, + historia wersji (M-09) |
| labor_rates | `labor_trades` (+ `labor_norms`, `difficulty_factors`) | + `tenant_id` |
| price_lists | `material_prices` | + `tenant_id`; opcjonalnie nagłówek cennika (dostawca, data, źródło importu) |
| documents | `offers` (bez pliku) | nowa `documents` (plik w S3: klucz, SHA-256, typ, rozmiar) + `offers.document_id` |
| audit_logs | `audit_log` | + `tenant_id`, + IP / user agent |
| tenant_settings | `company_settings` (singleton) | + `tenant_id` (unikalne), logo → S3 |
| – | `markets` | zostaje globalna, aktywny tylko PL (D-02) |
| – | `project_templates` | + `tenant_id` |

### 2.2 Zasady izolacji

1. **Aktywna firma jest w sesji po stronie serwera**, nie w żądaniu. Zmiana firmy: `POST /api/session/tenant` sprawdza członkostwo i zapisuje wybór w sesji. Frontend nigdy nie przesyła `tenant_id` do zapytań o dane.
2. Każde żądanie: middleware ustala `tenant_id` z sesji, weryfikuje aktywne członkostwo i rolę, otwiera transakcję i wykonuje `SET LOCAL app.tenant_id = '<uuid>'`.
3. **Warstwa aplikacji:** wszystkie zapytania przez repozytoria z filtrem firmy (jedno miejsce w kodzie), `get_or_404` zawsze z `tenant_id`.
4. **Warstwa bazy (RLS):** `ENABLE` + `FORCE ROW LEVEL SECURITY` na każdej tabeli firmy, polityka `USING (tenant_id = current_setting('app.tenant_id')::uuid)` i taka sama `WITH CHECK`. Brak ustawienia = brak wierszy.
5. **Role bazodanowe:** `wyceny_owner` (właściciel tabel, tylko migracje), `wyceny_app` (aplikacja: `NOSUPERUSER NOBYPASSRLS`, nie jest właścicielem tabel, tylko DML), `wyceny_admin_ro` (raporty operatora, osobne połączenie, audytowane). Hasła w menedżerze sekretów.
6. **Pliki:** klucze `tenants/{tenant_id}/documents/{uuid}.pdf`, bucket prywatny, pobieranie przez backend (sprawdza firmę i rolę) albo krótkotrwały presigned URL wydawany po sprawdzeniu.
7. **Identyfikatory:** nowe rekordy z UUID w API (lub zachowanie liczb całkowitych + kontrola firmy – decyzja w ADR-004). Zgadywanie id innej firmy daje 404, nie 403.
8. **Testy izolacji:** dwie firmy testowe, generator testów przechodzący po **wszystkich trasach API** i próbujący odczytu i zmiany zasobu drugiej firmy. Osobny test, że zapytanie bez `SET LOCAL` zwraca 0 wierszy.

## 3. Tożsamość, sesje i role

- Konto = e-mail + hasło (bcrypt jak dziś, ADR-006), weryfikacja e-maila, reset hasła tokenem jednorazowym (hash w bazie, ważność 1 h).
- **Sesje po stronie serwera** w tabeli `sessions` (lub Redis w przyszłości), identyfikator w cookie `HttpOnly; Secure; SameSite=Lax`, ochrona CSRF (token double-submit) dla metod zmieniających. Wylogowanie i zmiana hasła unieważniają sesje (ADR-005).
- Limit prób logowania i resetu (per konto i IP).
- **Role per członkostwo** (ADR-007):

| Uprawnienie | Owner | Admin | Estimator | Employee |
|---|:-:|:-:|:-:|:-:|
| Subskrypcja, płatności, usunięcie firmy, przekazanie własności | ✓ | – | – | – |
| Członkowie, zaproszenia, role (poza Owner) | ✓ | ✓ | – | – |
| Ustawienia firmy, stawki, współczynniki, narzuty domyślne | ✓ | ✓ | – | – |
| Biblioteki: materiały, ceny, zestawy, normy, szablony | ✓ | ✓ | ✓ | – |
| Projekty: tworzenie, edycja, wersje, oferty | ✓ | ✓ | ✓ | – |
| Podgląd projektów i ofert (bez kosztów wewnętrznych i marży) | ✓ | ✓ | ✓ | ✓ |
| Koszty wewnętrzne, marże, eksport XLSX | ✓ | ✓ | ✓ | – |

Zakres roli Employee wymaga potwierdzenia (D-03). Uprawnienia sprawdzane wyłącznie w backendzie, frontend tylko ukrywa niedostępne akcje.

## 4. Niezmienność kosztorysów i dokumentów

- Snapshot cen i norm w pozycjach zostaje (działa dziś).
- **Zatwierdzenie wersji:** wersja ze statusem `approved` jest tylko do odczytu. Edycja projektu po zatwierdzeniu tworzy nową wersję roboczą.
- **Oferta = dokument w S3** z SHA-256, numerem unikalnym w firmie, powiązaną zatwierdzoną wersją i zapisanymi opcjami. Ponowne pobranie zwraca oryginał.
- Zmiana cennika, stawek, marż domyślnych lub VAT w ustawieniach nie dotyka istniejących wersji (testy z etapu 5).

## 5. Infrastruktura i środowiska

| Element | Propozycja | Uwagi |
|---|---|---|
| Hosting | UE, decyzja D-01 (np. Hetzner, OVHcloud, Scaleway) | na pilotaż wystarczy 1 serwer VPS dla aplikacji + baza |
| Kontenery | Docker, `docker compose` na serwerze | bez Kubernetes (ADR-002) |
| Baza | PostgreSQL 16+: na start w kontenerze z pgBackRest/wal-g albo usługa zarządzana u dostawcy | decyzja D-01 |
| Storage | S3 kompatybilny w UE, bucket prywatny, wersjonowanie obiektów | osobny bucket na kopie |
| HTTPS | Caddy z automatycznymi certyfikatami | |
| Sekrety | zmienne środowiskowe z pliku poza repozytorium na serwerze (start), docelowo menedżer sekretów dostawcy | nic w repozytorium (zasada 6) |
| Środowiska | development (lokalnie, compose), staging (osobny serwer lub ten sam z osobną bazą i bucketem), production | dane testowe tylko na dev/staging |
| CI/CD | GitHub Actions: lint, typy, testy (SQLite i PostgreSQL), E2E, `alembic check`, skany zależności, build obrazu; wdrożenie na staging automatycznie, na produkcję po zatwierdzeniu | |
| Monitoring | błędy aplikacji (Sentry w regionie UE albo samodzielny GlitchTip – D-09), dostępność (zewnętrzny ping `/api/health` sprawdzający bazę), metryki serwera | dane osobowe filtrowane z raportów błędów |
| Logi | JSON na stdout z `request_id`, `tenant_id`, `user_id`; rotacja; retencja 30–90 dni | |
| Kopie | PostgreSQL: pełna kopia dzienna + WAL (odtwarzanie do punktu w czasie), kopia poza głównym dostawcą, test odtworzenia co miesiąc; S3: wersjonowanie i replikacja | cele RPO/RTO – D-08 |

## 6. Płatności i administracja SaaS (etap 8)

Tabele `plans`, `subscriptions`, `billing_events` (webhooki zapisywane z unikalnym identyfikatorem zdarzenia → idempotencja), limity planu sprawdzane w backendzie (liczba użytkowników, funkcje), statusy: `trial`, `active`, `past_due`, `suspended`, `cancelled`. Zawieszenie = tryb tylko do odczytu, nie usuwanie danych. Fakturowanie abonamentu SaaS całkowicie oddzielone od ofert i dokumentów, które firmy wystawiają swoim klientom. Wybór operatora płatności po porównaniu (przed etapem 8, D-12).

## 7. Czego świadomie nie robimy

Mikroserwisy, Kubernetes, osobna baza na firmę, zmiana frameworka backendu lub frontendu, przepisywanie silnika. Każda z tych zmian wymagałaby osobnego, udokumentowanego uzasadnienia.
