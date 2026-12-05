# DATABASE_SCHEMA – model danych

Wersja: 0.1 (etap 1) · PostgreSQL 18 · SQLAlchemy 2 + Alembic

## 0. Konwencje

- Klucze główne: `bigint` (identity). Publiczne identyfikatory plików: `uuid`.
- **`company_id bigint NOT NULL REFERENCES companies`** w każdej tabeli danych (oznaczone ⓒ). Unikalności zawsze zawierają `company_id`.
- `created_at`, `updated_at` – `timestamptz` (UTC); `created_by`, `updated_by` – `users.id` tam, gdzie potrzebna rozliczalność.
- Daty z zakresem obowiązywania: `valid_from date NOT NULL`, `valid_to date NULL` (włącznie; `NULL` = bezterminowo). Brak nakładania się okresów wymuszony ograniczeniem `EXCLUDE USING gist (... WITH =, daterange(valid_from, valid_to, '[]') WITH &&)` (rozszerzenie `btree_gist`).
- **Nie nadpisujemy historii**: zmiana warunków = nowy wiersz z nową datą obowiązywania; poprzedni dostaje `valid_to`. Edycja wiersza, który już obowiązywał, tylko przez korektę z wpisem w `audit_log`.
- Kwoty `numeric(14,2)`, stawki `numeric(14,4)`, kursy `numeric(12,6)`, etat `numeric(5,4)`.
- Czas pracy: `integer` minuty. Godziny wpisu: `time` (czas lokalny firmy).
- Statusy jako `text` + `CHECK (status IN (...))` (łatwiejsze migracje niż typy `ENUM`).
- Miękkie usuwanie (`archived_at`) tylko dla kartotek (pracownicy, projekty). Dane rozliczeniowe nie są usuwane.

## 1. Diagram (uproszczony)

```
companies ─┬─ company_settings
           ├─ users ── user_sessions, login_attempts
           ├─ teams ── positions
           ├─ employees ─┬─ employment_terms (umowa, etat, zespół, przełożony, system czasu, harmonogram) [historia]
           │             ├─ pay_terms (kwota, waluta, rodzaj, jednostka) [historia]
           │             ├─ timesheets ── timesheet_days ── time_allocations ──► projects / tasks
           │             │       └─ timesheet_revisions
           │             ├─ monthly_time_records (ewidencja – migawka)
           │             ├─ leave_entitlements, leave_requests ── leave_request_days
           │             └─ labor_costs (zamrożone koszty) ──► exchange_rates
           ├─ work_schedules ── work_schedule_days
           ├─ period_locks
           ├─ projects ─┬─ project_members
           │            └─ tasks ── task_comments
           ├─ trips ── trip_expenses (etap 8)
           ├─ files, notifications, audit_log
globalne: currencies, exchange_rates, public_holidays
```

## 2. Organizacja i dostęp

### `companies`
| Kolumna | Typ | Uwagi |
|---|---|---|
| id | bigint PK | |
| name | text NOT NULL | |
| tax_id | text | NIP |
| address | text | |
| timezone | text NOT NULL DEFAULT 'Europe/Warsaw' | |
| report_currency | char(3) NOT NULL DEFAULT 'PLN' FK currencies | |
| logo_file_id | uuid FK files | |

### `company_settings` ⓒ (1:1)
| Kolumna | Typ | Uwagi |
|---|---|---|
| night_start | time NOT NULL DEFAULT '22:00' | pora nocna: 8 h w przedziale 21–7, wg regulaminu firmy |
| week_starts_on | smallint DEFAULT 1 | poniedziałek |
| default_settlement_months | smallint DEFAULT 1 | okres rozliczeniowy |
| overtime_annual_limit_h | smallint DEFAULT 150 | |
| timesheet_reminder_dow | smallint | dzień przypomnienia o karcie |
| fx_policy | text DEFAULT 'last_table_before_period_end' | `CURRENCY_DESIGN.md` §4 |
| employer_cost_mode | text DEFAULT 'none' | `none` / `factor` |

### `users` (konta) ⓒ
| Kolumna | Typ | Uwagi |
|---|---|---|
| id | bigint PK | |
| email | citext NOT NULL | UNIQUE(company_id, email) – przy SaaS do zmiany na globalne + członkostwa |
| password_hash | text | bcrypt |
| role | text NOT NULL | `OWNER`, `ADMIN`, `MANAGER`, `EMPLOYEE`, `ACCOUNTANT` |
| employee_id | bigint NULL FK employees UNIQUE | konto ↔ kartoteka (księgowa może nie mieć kartoteki) |
| active | bool | |
| must_change_password | bool | |
| token_version | int | |
| last_login_at | timestamptz | |

`user_sessions`, `login_attempts` – jak w wycenach (etap 4a).

### `teams` ⓒ, `positions` ⓒ
`teams(id, name, manager_user_id FK users, parent_team_id NULL, archived_at)`; `positions(id, name, archived_at)`. Unikalność nazwy w firmie.

## 3. Pracownicy i warunki zatrudnienia

### `employees` ⓒ – kartoteka (dane stałe)
| Kolumna | Typ | Uwagi |
|---|---|---|
| id | bigint PK | |
| first_name, last_name | text NOT NULL | |
| photo_file_id | uuid FK files | |
| email, phone | text | kontakt służbowy |
| address_street, address_postal_code, address_city, address_country | text | |
| employee_no | text | UNIQUE(company_id, employee_no) |
| cooperation_start | date NOT NULL | pierwsza data współpracy |
| cooperation_end | date | |
| status | text | `active`, `suspended` (np. urlop wychowawczy), `ended` – wyliczany z warunków, przechowywany dla filtrów |
| prior_seniority_months | int DEFAULT 0 | staż z poprzednich okresów (świadectwa, zaświadczenie ZUS) – do wymiaru urlopu |
| education_seniority_months | int DEFAULT 0 | okres nauki wliczany do stażu urlopowego |
| archived_at | timestamptz | |

### `employment_terms` ⓒ – warunki współpracy w czasie (historia)
Każda zmiana umowy, etatu, stanowiska, zespołu, przełożonego, harmonogramu = nowy wiersz.

| Kolumna | Typ | Uwagi |
|---|---|---|
| id | bigint PK | |
| employee_id | FK employees | |
| valid_from, valid_to | date | EXCLUDE – bez nakładania (jedna aktywna umowa na raz w MVP; równoległe umowy – patrz uwaga) |
| contract_type | text | `UOP` (umowa o pracę), `UZ` (zlecenie); `UOD`, `B2B` dopuszczone w CHECK na przyszłość, w MVP bez ekranów i reguł (D-08) |
| contract_subtype | text | np. `okres_probny`, `czas_okreslony`, `czas_nieokreslony` |
| fte | numeric(5,4) | wymiar etatu (1.0000, 0.5000, 0.7500); dla UZ/B2B – planowany udział, informacyjnie |
| working_time_system | text | `podstawowy`, `rownowazny`, `zadaniowy`, `ruchomy`, `brak` (UZ/UOD/B2B) |
| settlement_months | smallint | okres rozliczeniowy (1, 3, 4, 12) |
| schedule_id | FK work_schedules | |
| position_id | FK positions | |
| team_id | FK teams | |
| manager_user_id | FK users | bezpośredni przełożony (nadpisuje kierownika zespołu) |
| requires_formal_record | bool | czy generować miesięczną ewidencję (UOP: zawsze; UZ/B2B samozatrudniony: ewidencja godzin dla min. stawki godzinowej) |
| leave_policy | text | `kodeks` (UOP) / `umowna` / `brak` |
| contractual_leave_days | smallint | dni wolne z umowy (UZ/B2B) |
| change_reason | text | np. „aneks – zmiana etatu” |
| created_by | FK users | |

Uwaga: równoległe umowy tego samego pracownika (np. UOP + zlecenie) – **poza MVP**; model pozwala je dodać przez kolumnę `engagement_no` w ograniczeniu EXCLUDE.

### `pay_terms` ⓒ – warunki wynagrodzenia (historia)
| Kolumna | Typ | Uwagi |
|---|---|---|
| id | bigint PK | |
| employee_id | FK employees | |
| employment_terms_id | FK employment_terms NULL | powiązanie z umową |
| component | text | `base` (podstawa), `fixed` (stały składnik), `additional` (dodatkowy) |
| pay_kind | text | `hourly`, `monthly`, `daily`, `lump_sum` |
| unit | text | `hour`, `month`, `day`, `one_time` |
| amount | numeric(14,4) NOT NULL CHECK (amount >= 0) | |
| currency | char(3) FK currencies | ISO 4217 |
| valid_from, valid_to | date | EXCLUDE dla (employee_id, component='base') |
| status | text | `draft`, `active`, `superseded`, `cancelled` |
| label | text | np. „dodatek za kierowanie zespołem” |
| cost_hourly_rate | numeric(14,4) NULL | stawka godzinowa kosztu ustawiana przez pracodawcę (dla pensji miesięcznej/dziennej; D-05), w walucie `currency` |
| employer_cost_factor | numeric(6,4) NULL | szacunkowy mnożnik kosztu pracodawcy (np. 1.2048) – wpisywany ręcznie, **nie liczony przez system** |
| created_by | FK users | |

Szczegóły i przykłady: `CURRENCY_DESIGN.md`.

## 4. Kalendarz i harmonogramy

### `public_holidays` (globalna)
`(date PK, name, country char(2) DEFAULT 'PL')` – generowane algorytmem (Wielkanoc ruchoma) na 10 lat do przodu, w tym 24 grudnia od 2025 r.; edytowalne przez administratora instalacji.

### `work_schedules` ⓒ, `work_schedule_days` ⓒ
Wzorzec pracy (nie grafik dzienny):
- `work_schedules(id, name, cycle_days smallint DEFAULT 7, daily_norm_min int DEFAULT 480)`
- `work_schedule_days(schedule_id, day_index smallint, start_time time, end_time time, break_min int, is_working bool)` – np. pn–pt 07:00–15:00.

Grafiki indywidualne (system równoważny, zmiany) – **poza MVP**; w MVP harmonogram służy do podpowiedzi w karcie i do wyliczenia normy.

## 5. Ewidencja czasu pracy

Szczegóły zasad: `TIME_TRACKING_DESIGN.md`.

### `timesheets` ⓒ – tygodniowa karta
| Kolumna | Typ | Uwagi |
|---|---|---|
| id | bigint PK | |
| employee_id | FK employees | |
| week_start | date NOT NULL CHECK (extract(isodow from week_start)=1) | UNIQUE(company_id, employee_id, week_start) |
| status | text | `draft`, `submitted`, `approved`, `rejected`, `locked` |
| submitted_at, approved_at, rejected_at | timestamptz | |
| approved_by, rejected_by | FK users | |
| rejection_reason | text | wymagany przy `rejected` (CHECK) |
| employee_comment | text | |
| version | int NOT NULL DEFAULT 1 | optymistyczna blokada (konflikty edycji telefon / komputer) |
| total_minutes | int | suma dni (denormalizacja do list) |

### `timesheet_days` ⓒ – dzień w karcie
| Kolumna | Typ | Uwagi |
|---|---|---|
| id | bigint PK | |
| timesheet_id | FK timesheets ON DELETE CASCADE | |
| employee_id | FK employees | denormalizacja dla unikalności |
| work_date | date | **UNIQUE(company_id, employee_id, work_date)** – ten sam dzień nie może być w dwóch kartach |
| day_type | text | `work`, `remote`, `business_trip`, `day_off` (wolne z harmonogramu), `holiday`, `leave`, `sick`, `absence_excused`, `absence_unexcused`, `other` |
| start_time, end_time | time NULL | `end_time <= start_time` = praca przez północ |
| break_minutes | int DEFAULT 0 | suma przerw (wariant prosty) |
| breaks | jsonb NULL | opcjonalnie lista `[{"from":"12:00","to":"12:30","paid":false}]` – gdy podana, `break_minutes` liczone z niej |
| worked_minutes | int | wyliczane przez serwer, nigdy z klienta |
| night_minutes | int | wyliczane |
| leave_request_id | FK leave_requests NULL | dzień nieobecności powiązany z wnioskiem |
| comment | text | |
| CHECK | | `day_type IN ('work','remote','business_trip')` ⇒ start/end NOT NULL; w przeciwnym razie start/end NULL |

### `time_allocations` ⓒ – czas projektowy
| Kolumna | Typ | Uwagi |
|---|---|---|
| id | bigint PK | |
| timesheet_day_id | FK timesheet_days ON DELETE CASCADE | |
| category | text | `project`, `internal`, `other` |
| project_id | FK projects NULL | wymagany gdy `project` |
| task_id | FK tasks NULL | musi należeć do `project_id` |
| minutes | int CHECK (minutes > 0) | |
| note | text | |
| UNIQUE | | (timesheet_day_id, category, project_id, task_id) – brak zdublowanych wierszy |

Reguła: `SUM(minutes) <= worked_minutes` dnia – sprawdzana w serwisie przy zapisie i jako warunek wysłania karty; dodatkowo wyzwalacz `CONSTRAINT TRIGGER ... DEFERRABLE INITIALLY DEFERRED` jako zabezpieczenie bazy. Godziny przypisane są do konkretnego dnia konkretnego pracownika (unikalny), więc tych samych godzin nie da się rozliczyć dwa razy.

### `timesheet_revisions` ⓒ – historia zmian
`(id, timesheet_id, revision_no, changed_at, changed_by, reason text NOT NULL, status_before, status_after, snapshot jsonb)` – migawka karty (dni + przydziały) **przed** zmianą. Zapisywana przy każdej zmianie statusu i przy każdej korekcie karty zatwierdzonej.

### `period_locks` ⓒ
`(id, period_month date /* 1. dzień miesiąca */, scope text /* 'company' | 'team' */, team_id NULL, locked_at, locked_by, unlocked_at, unlocked_by, unlock_reason)`. Zablokowany miesiąc: karty `locked`, koszty zamrożone, ewidencja potwierdzona.

### `monthly_time_records` ⓒ – miesięczna ewidencja (migawka)
| Kolumna | Typ | Uwagi |
|---|---|---|
| id | bigint PK | |
| employee_id | FK employees | |
| period_month | date | UNIQUE(company_id, employee_id, period_month, revision) |
| revision | int | kolejne wygenerowania po korektach |
| status | text | `generated`, `confirmed`, `superseded` |
| employment_terms_id | FK | warunki, wg których liczono |
| norm_minutes | int | wymiar czasu pracy w miesiącu (dla UOP) |
| worked_minutes, night_minutes, sunday_minutes, holiday_minutes | int | |
| overtime_daily_minutes, overtime_weekly_minutes | int | nadgodziny dobowe / z przekroczenia przeciętnej tygodniowej (na koniec okresu rozliczeniowego) |
| overtime_50_minutes, overtime_100_minutes | int | podział wg dodatku |
| days_off_detail | jsonb | dni wolne i ich podstawa (W5, za niedzielę, za święto, za nadgodziny) |
| absences_detail | jsonb | rodzaj i wymiar nieobecności |
| days | jsonb | wiersze dzienne: data, od, do, godziny, noc, nadgodziny, rodzaj dnia, nieobecność |
| warnings | jsonb | naruszenia odpoczynku 11 h / 35 h, praca w tej samej dobie itd. |
| rules_version | text | wersja reguł obliczeń (odtwarzalność) |
| generated_at, generated_by, confirmed_at, confirmed_by | | |
| pdf_file_id | uuid FK files | wygenerowany dokument |

## 6. Urlopy i nieobecności

### `leave_types` ⓒ
| Kolumna | Typ | Uwagi |
|---|---|---|
| code | text | UNIQUE(company_id, code): `WYPOCZYNKOWY`, `NA_ZADANIE`, `BEZPLATNY`, `OKOLICZNOSCIOWY`, `OPIEKA_188`, `OPIEKUNCZY_173`, `SILA_WYZSZA`, `CHOROBA`, `INNA` |
| name | text | |
| applies_to | text[] | rodzaje umów, np. `{UOP}`; urlop umowny dla UZ/B2B: osobny typ `WOLNE_UMOWNE` |
| unit | text | `day` / `hour` (urlop wypoczynkowy liczony w godzinach wg wymiaru dnia) |
| paid | bool | informacyjnie (system nie liczy wynagrodzeń) |
| has_entitlement | bool | czy ma limit/saldo |
| consumes_type_code | text NULL | `NA_ZADANIE` zużywa limit `WYPOCZYNKOWY` |
| annual_limit | numeric(6,2) NULL | np. 4 dni (na żądanie), 2 dni (art. 188), 5 dni (opiekuńczy) |
| requires_approval | bool | |
| requires_document | bool | np. okolicznościowy, L4 |
| active | bool | |

Słownik startowy wypełnia seed; firma może dodawać własne typy.

### `leave_entitlements` ⓒ – uprawnienie roczne
`(id, employee_id, leave_type_id, year smallint, entitled_minutes int, carried_over_minutes int, adjustment_minutes int, calculation jsonb /* jak policzono: staż, etat, proporcja, zaokrąglenia */, status 'calculated'|'confirmed', confirmed_by)`. UNIQUE(company_id, employee_id, leave_type_id, year). Saldo = uprawnienie + przeniesienie + korekta − wykorzystanie (z `leave_request_days` wniosków zatwierdzonych) – liczone, nie przechowywane.

### `leave_requests` ⓒ
`(id, employee_id, leave_type_id, date_from, date_to, partial_minutes NULL, status 'draft'|'submitted'|'approved'|'rejected'|'cancelled'|'withdrawn', reason, decision_comment, decided_by, decided_at, attachment_file_id, created_by /* może admin w imieniu pracownika, np. L4 */)`.

### `leave_request_days` ⓒ
`(leave_request_id, work_date, minutes)` – rozpisanie na dni robocze wg harmonogramu i etatu (dni wolne i święta pomijane). UNIQUE(company_id, employee_id, work_date, leave_request_id). Wnioski zatwierdzone nie mogą się nakładać (sprawdzane w serwisie).

## 7. Projekty i zadania

### `projects` ⓒ
| Kolumna | Typ | Uwagi |
|---|---|---|
| id | bigint PK | |
| number | text | UNIQUE(company_id, number) |
| name | text NOT NULL | |
| client_name | text | w MVP tekst; słownik klientów później |
| location | text | |
| start_date, end_date | date | |
| status | text | `planned`, `active`, `on_hold`, `completed`, `cancelled` |
| budget_minutes | int | budżet godzinowy |
| planned_cost | numeric(14,2) | w PLN |
| manager_user_id | FK users | |
| archived_at | timestamptz | |

Czas i koszt rzeczywisty są **wyliczane** (z `time_allocations` i `labor_costs`), nie przechowywane.

### `project_members` ⓒ
`(project_id, employee_id, role text, valid_from, valid_to)` – pracownik może wpisywać czas tylko na projekty, w których jest członkiem (ustawienie, domyślnie włączone).

### `tasks` ⓒ
`(id, project_id NULL /* zadanie wewnętrzne */, title, description, due_date, priority 'low'|'normal'|'high'|'urgent', status 'todo'|'in_progress'|'review'|'done'|'cancelled', assignee_employee_id, sort_order, created_by, completed_at)`.

### `task_comments` ⓒ
`(id, task_id, author_user_id, body, created_at, edited_at)`. Historia zmian zadań – w `audit_log` (`entity='task'`), bez osobnej tabeli.

## 8. Waluty i koszty

Szczegóły: `CURRENCY_DESIGN.md`.

### `currencies` (globalna)
`(code char(3) PK, name, minor_units smallint, nbp_table char(1) NULL /* 'A'|'B' */, active bool)`.

### `exchange_rates` (globalna)
| Kolumna | Typ | Uwagi |
|---|---|---|
| id | bigint PK | |
| currency | char(3) FK | |
| source | text DEFAULT 'NBP' | |
| table_type | char(1) | `A`, `B`, `C` |
| table_no | text | np. `236/A/NBP/2026` |
| rate_kind | text | `mid`, `bid`, `ask` |
| rate | numeric(12,6) | PLN za 1 jednostkę waluty (NBP podaje już przeliczone na 1 jednostkę) |
| effective_date | date | data tabeli |
| fetched_at | timestamptz | |
| UNIQUE | | (source, table_type, currency, rate_kind, effective_date) |

Kursy nie są nigdy aktualizowane w miejscu. Ewentualna korekta NBP = nowy wiersz z `superseded_by`.

### `labor_costs` ⓒ – koszty pracy
| Kolumna | Typ | Uwagi |
|---|---|---|
| id | bigint PK | |
| employee_id | FK | |
| period_month | date | |
| project_id | FK projects NULL | `NULL` = czas nieprzypisany / wewnętrzny |
| task_id | FK NULL | |
| minutes | int | |
| pay_terms_id | FK pay_terms | stawka użyta do obliczenia |
| unit_rate | numeric(14,4) | stawka godzinowa efektywna w walucie wynagrodzenia |
| amount | numeric(14,2) | koszt bazowy w walucie wynagrodzenia |
| currency | char(3) | |
| exchange_rate_id | FK exchange_rates NULL | `NULL` gdy PLN |
| rate_used | numeric(12,6) | kopia kursu (odporność na zmiany słownika) |
| amount_pln | numeric(14,2) | |
| employer_cost_pln | numeric(14,2) NULL | szacunek, gdy podano mnożnik |
| overtime_minutes | int | |
| status | text | `provisional` (liczone na bieżąco), `frozen` (po blokadzie okresu) |
| calc_version | text | |
| frozen_at | timestamptz | |

Koszty `frozen` nie są przeliczane przy nowych kursach ani zmianach stawek; korekta = odblokowanie okresu (z powodem) i ponowne zamrożenie z nową rewizją.

## 9. Delegacje i wydatki (etap 8)

- `trips` ⓒ: `(id, employee_id, project_id NULL, purpose, destination, country char(2), is_foreign bool, start_at timestamptz, end_at timestamptz, status 'draft'|'submitted'|'approved'|'rejected'|'settled', approved_by, advance_amount, advance_currency)`.
- `trip_expenses` ⓒ: `(id, trip_id NULL, employee_id, project_id NULL, category 'accommodation'|'transport'|'per_diem'|'meals'|'other', expense_date, amount numeric(14,2), currency, exchange_rate_id, rate_used, amount_pln, description, receipt_file_id, status)`.
- `per_diem_rates` (globalna): `(country char(2), currency, amount, accommodation_limit, valid_from, valid_to)` – stawki diet z rozporządzenia, wprowadzane jako dane (nie stałe w kodzie). System wylicza dietę **szacunkowo** dla kontroli kosztów, nie jako rozliczenie księgowe.

## 10. Pozostałe

- `files` ⓒ: `(id uuid PK, storage_key, original_name, content_type, size_bytes, sha256, uploaded_by, uploaded_at, entity text, entity_id bigint)`.
- `notifications` ⓒ: `(id, user_id, kind, title, body, link, payload jsonb, created_at, read_at, emailed_at)`.
- `audit_log` ⓒ: jak w wycenach – `(id, ts, user_id, action, entity, entity_id, detail jsonb)`; dodatkowo `ip_hash`.

## 11. Indeksy kluczowe

- `timesheets (company_id, status, week_start)` – listy do zatwierdzenia.
- `timesheet_days (company_id, employee_id, work_date)` – unikalny.
- `time_allocations (project_id)`, `labor_costs (company_id, period_month, project_id)`.
- `leave_request_days (company_id, employee_id, work_date)`.
- `employment_terms (employee_id, valid_from)` + EXCLUDE gist.
- `exchange_rates (currency, table_type, rate_kind, effective_date DESC)`.

## 12. Migracje

- Alembic, jedna gałąź, polecenie `python -m app.migrate` z blokadą doradczą (z wycen).
- Pierwsza migracja: rozszerzenia `citext`, `btree_gist`; tabele globalne; firma startowa tworzona przez `python -m app.setup --company "..." --owner-email ...`.
- CI: `upgrade head` → `alembic check` → `downgrade base` → `upgrade head` na PostgreSQL.
