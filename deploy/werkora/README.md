# Werkora – jedna domena (staging)

Caddy przed trzema modułami (szczegóły w [`Caddyfile`](Caddyfile)):

| Ścieżka | Usługa |
|---|---|
| `/` i `/api/*` | Wyceny + platforma kont (logowanie, firmy, moduły) |
| `/czas/`, `/api/v1/*` | Czas pracy (build `VITE_WERKORA=1`, sesja z platformy) |
| `/plan/` | Projektowanie (statyczna PWA, build `VITE_WERKORA=1`) |

Start (opis kroków jest też na górze [`compose.yml`](compose.yml)):

```bash
cd deploy/werkora && cp env.example .env     # sekrety, PUBLIC_URL, WERKORA_SITE
docker compose up -d --build wyceny-db
docker compose run --rm wyceny-migrate
docker compose run --rm wyceny-migrate python -m app.seed --admin-email szef@firma.pl --generate-password --company-name "Firma"
docker compose run --rm wyceny-migrate python -m app.platform firms                      # UUID firmy
docker compose run --rm wyceny-migrate python -m app.platform enable --tenant <UUID> --module TIME
docker compose run --rm wyceny-migrate python -m app.platform enable --tenant <UUID> --module PROJECTS
# PLATFORM_TENANT_ID w .env: puste = wiele firm, UUID = jedna firma
docker compose run --rm czas-migrate
docker compose up -d
```

**Jedna baza danych** (od 13.12): Czas pracy działa w tej samej bazie PostgreSQL co Wyceny, w schemacie `czas`
z własną rolą (`initdb/10-czas.sh`, `DATABASE_SCHEMA=czas`). Plan dalszego łączenia danych: `docs/DECISIONS.md` (D-W5).

**Wiele firm i RLS** (faza 2): aplikacja Czasu łączy się rolą `czas_app` (nie właściciel tabel), więc
polityki RLS w bazie oddzielają firmy (`app.company_id` / `app.tenant_id`). Migracje robi `czas-migrate`
rolą właściciela `czas`. Każda firma Werkory dostaje własną firmę w Czasie przy pierwszym wejściu szefa.
Wspólne dane (faza 3): `wyceny-migrate` nadaje `czas_app` odczyt zleceń i klientów Wycen – projekt w Czasie pracy
wybiera zlecenie z Wycen. Własne logowanie Czasu (bez platformy) w tym układzie nie działa – w Werkorze loguje platforma.
Wolumen bazy z fazy 1 (bez roli `czas_app`) trzeba założyć od nowa albo dodać rolę ręcznie wg `initdb/10-czas.sh`.

Pierwsze wejście szefa do Czasu pracy zakłada tam firmę (D-W2 w `docs/DECISIONS.md`).

**Sprawdzone 2026-12-11** (bez kontenerów – Docker Hub odrzucał pobieranie obrazów, 429): ta sama konfiguracja
Caddy z usługami uruchomionymi lokalnie (`CZAS_UPSTREAM`, `WYCENY_UPSTREAM`, `PLAN_ROOT`), test w przeglądarce:
przekierowanie z `/czas/` na logowanie i z powrotem, przełączanie Czas pracy → Wyceny → Projektowanie,
wylogowanie z Czasu pracy kończy sesję platformy, monter z hasłem startowym (komunikat zamiast pętli),
monter bez Wycen widzi tylko Czas pracy.

**Nie jest to wdrożenie produkcyjne:** brak kopii zapasowych (w Wycenach są w `apps/wyceny/deploy`
– WAL-G + S3), magazyn dokumentów lokalny. Produkcja – po decyzji Karola o serwerze i domenie.
