# DATABASE_SCHEMA – schemat bazy danych

> Wygenerowano automatycznie z modeli SQLAlchemy (`backend/app/models.py`), 2026-12-05. Migracja Alembic `12fab7601da0` (jedyna) jest zgodna z modelami (`alembic check`: brak różnic).

## Przechowywanie fizyczne i lokalizacja (stan rzeczywisty)

- Plik bazy: `backend/wyceny.db` (ścieżka względna z `DATABASE_URL=sqlite:///./wyceny.db`, `start.bat` uruchamia aplikację z katalogu `backend`). U Karola według notatek z instalacji: `C:\Users\Karol\Documents\wyceny\backend\wyceny.db` (nie weryfikowano na komputerze).
- **Kwoty w SQLite:** kolumny `NUMERIC` są fizycznie zapisywane jako `REAL` (double) lub `INTEGER` – sprawdzone `typeof()` na bazie z danymi demo (`projects.total_net` = real 27725.08). SQLAlchemy odczytuje je jako `Decimal` z zaokrągleniem do skali kolumny. Zapisy wersji (`project_versions.data`, JSON) trzymają kwoty jako tekst. Zob. MASTER_AUDIT H-09.
- Logo firmy: BLOB w `company_settings.logo`. PDF ofert nie są zapisywane.
- Docelowy schemat PostgreSQL i model firm: TARGET_ARCHITECTURE.md §2, MIGRATION_PLAN.md.

## Uwagi ogólne

- Silnik: PostgreSQL 16 (docelowo) lub SQLite (instalacja lokalna Karola, testy). Typy pieniężne: `NUMERIC(14,2)` (kwoty), `NUMERIC(14,4)` (ceny, ilości), `NUMERIC(8,4)` (procenty, współczynniki).
- **Brak kolumny firmy (tenant)** w jakiejkolwiek tabeli – jedna firma na instalację.
- Daty `DateTime(timezone=True)`; w SQLite strefa czasowa nie jest zapisywana (zob. MASTER_AUDIT M-05).
- Kolumny JSON: `projects.surcharges/level_factors/condition_factors/conditions`, `project_versions.data/totals`, `audit_log.detail`, `project_templates.data`, `materials.attributes`.
- Usuwanie projektu jest miękkie (`projects.deleted_at`). Historia cen materiałów: tylko dopisywanie.

## Tabele

### `assemblies`

| Kolumna | Typ | Null | Klucz / ograniczenia |
|---|---|---|---|
| id | INTEGER | nie | PK |
| code | VARCHAR(50) | nie | UNIQUE |
| name | VARCHAR(300) | nie |  |
| category | VARCHAR(100) | nie |  |
| unit | VARCHAR(20) | nie |  |
| description | TEXT | nie |  |
| tools | TEXT | nie |  |
| version | INTEGER | nie |  |
| is_demo | BOOLEAN | nie |  |
| archived | BOOLEAN | nie |  |
| created_at | DATETIME | nie |  |
| updated_at | DATETIME | nie |  |

### `clients`

| Kolumna | Typ | Null | Klucz / ograniczenia |
|---|---|---|---|
| id | INTEGER | nie | PK |
| name | VARCHAR(300) | nie |  |
| contact_person | VARCHAR(200) | nie |  |
| email | VARCHAR(200) | nie |  |
| phone | VARCHAR(50) | nie |  |
| address | TEXT | nie |  |
| tax_id | VARCHAR(50) | nie |  |
| notes | TEXT | nie |  |
| created_at | DATETIME | nie |  |
| updated_at | DATETIME | nie |  |

### `company_settings`

| Kolumna | Typ | Null | Klucz / ograniczenia |
|---|---|---|---|
| id | INTEGER | nie | PK |
| name | VARCHAR(300) | nie |  |
| address | TEXT | nie |  |
| tax_id | VARCHAR(50) | nie |  |
| email | VARCHAR(200) | nie |  |
| phone | VARCHAR(50) | nie |  |
| website | VARCHAR(200) | nie |  |
| bank_account | VARCHAR(100) | nie |  |
| logo | BLOB | tak |  |
| logo_mime | VARCHAR(50) | tak |  |
| offer_color | VARCHAR(10) | nie |  |
| offer_validity_days | INTEGER | nie |  |
| payment_terms | TEXT | nie |  |
| warranty_terms | TEXT | nie |  |
| exclusions | TEXT | nie |  |
| offer_footer | TEXT | nie |  |
| signature_name | VARCHAR(200) | nie |  |
| project_number_prefix | VARCHAR(20) | nie |  |
| default_surcharges | JSON | nie |  |
| crew_size | INTEGER | nie |  |
| hours_per_day | NUMERIC(8, 4) | nie |  |
| created_at | DATETIME | nie |  |
| updated_at | DATETIME | nie |  |

### `difficulty_factors`

| Kolumna | Typ | Null | Klucz / ograniczenia |
|---|---|---|---|
| code | VARCHAR(50) | nie | PK |
| name | VARCHAR(200) | nie |  |
| kind | VARCHAR(20) | nie |  |
| multiplier | NUMERIC(8, 4) | nie |  |
| sort | INTEGER | nie |  |
| is_demo | BOOLEAN | nie |  |

### `labor_norms`

| Kolumna | Typ | Null | Klucz / ograniczenia |
|---|---|---|---|
| id | INTEGER | nie | PK |
| code | VARCHAR(50) | nie | UNIQUE |
| name | VARCHAR(300) | nie |  |
| category | VARCHAR(100) | nie |  |
| unit | VARCHAR(20) | nie |  |
| norm_hours | NUMERIC(14, 4) | nie |  |
| hours_difficult | NUMERIC(14, 4) | tak |  |
| hours_very_difficult | NUMERIC(14, 4) | tak |  |
| trade_name | VARCHAR(100) | nie |  |
| conditions_note | TEXT | nie |  |
| reference | VARCHAR(100) | nie |  |
| is_demo | BOOLEAN | nie |  |
| archived | BOOLEAN | nie |  |
| created_at | DATETIME | nie |  |
| updated_at | DATETIME | nie |  |

### `labor_trades`

| Kolumna | Typ | Null | Klucz / ograniczenia |
|---|---|---|---|
| id | INTEGER | nie | PK |
| name | VARCHAR(100) | nie |  |
| market | VARCHAR(2) | nie |  |
| currency | VARCHAR(3) | nie |  |
| hourly_rate | NUMERIC(14, 4) | nie |  |
| is_demo | BOOLEAN | nie |  |
| created_at | DATETIME | nie |  |
| updated_at | DATETIME | nie |  |

UNIQUE (name, market)

### `manufacturers`

| Kolumna | Typ | Null | Klucz / ograniczenia |
|---|---|---|---|
| id | INTEGER | nie | PK |
| name | VARCHAR(200) | nie | UNIQUE |

### `markets`

| Kolumna | Typ | Null | Klucz / ograniczenia |
|---|---|---|---|
| code | VARCHAR(2) | nie | PK |
| name | VARCHAR(100) | nie |  |
| currency | VARCHAR(3) | nie |  |
| default_vat | NUMERIC(8, 4) | nie |  |
| vat_rates | JSON | nie |  |
| language | VARCHAR(2) | nie |  |

### `material_categories`

| Kolumna | Typ | Null | Klucz / ograniczenia |
|---|---|---|---|
| id | INTEGER | nie | PK |
| parent_id | INTEGER | tak | FK → material_categories.id |
| name | VARCHAR(200) | nie |  |
| sort | INTEGER | nie |  |

UNIQUE (parent_id, name)

### `project_templates`

| Kolumna | Typ | Null | Klucz / ograniczenia |
|---|---|---|---|
| id | INTEGER | nie | PK |
| name | VARCHAR(200) | nie | UNIQUE |
| object_type | VARCHAR(100) | nie |  |
| area_m2 | NUMERIC(14, 4) | tak |  |
| description | TEXT | nie |  |
| data | JSON | nie |  |
| is_demo | BOOLEAN | nie |  |
| created_at | DATETIME | nie |  |
| updated_at | DATETIME | nie |  |

### `suppliers`

| Kolumna | Typ | Null | Klucz / ograniczenia |
|---|---|---|---|
| id | INTEGER | nie | PK |
| name | VARCHAR(200) | nie | UNIQUE |
| contact | TEXT | nie |  |
| email | VARCHAR(200) | nie |  |
| phone | VARCHAR(50) | nie |  |
| country | VARCHAR(2) | nie |  |
| currency | VARCHAR(3) | nie |  |
| discount_pct | NUMERIC(8, 4) | nie |  |
| terms | TEXT | nie |  |
| is_demo | BOOLEAN | nie |  |
| active | BOOLEAN | nie |  |
| created_at | DATETIME | nie |  |
| updated_at | DATETIME | nie |  |

### `users`

| Kolumna | Typ | Null | Klucz / ograniczenia |
|---|---|---|---|
| id | INTEGER | nie | PK |
| email | VARCHAR(200) | nie | UNIQUE |
| name | VARCHAR(200) | nie |  |
| password_hash | VARCHAR(200) | nie |  |
| role | VARCHAR(20) | nie |  |
| active | BOOLEAN | nie |  |
| created_at | DATETIME | nie |  |
| updated_at | DATETIME | nie |  |

### `assembly_equipment`

| Kolumna | Typ | Null | Klucz / ograniczenia |
|---|---|---|---|
| id | INTEGER | nie | PK |
| assembly_id | INTEGER | nie | FK → assemblies.id ON DELETE CASCADE |
| name | VARCHAR(200) | nie |  |
| unit | VARCHAR(20) | nie |  |
| quantity | NUMERIC(14, 4) | nie |  |
| unit_cost | NUMERIC(14, 4) | nie |  |
| currency | VARCHAR(3) | nie |  |
| sort | INTEGER | nie |  |

### `assembly_labor`

| Kolumna | Typ | Null | Klucz / ograniczenia |
|---|---|---|---|
| id | INTEGER | nie | PK |
| assembly_id | INTEGER | nie | FK → assemblies.id ON DELETE CASCADE |
| labor_norm_id | INTEGER | nie | FK → labor_norms.id |
| quantity | NUMERIC(14, 4) | nie |  |
| sort | INTEGER | nie |  |

### `audit_log`

| Kolumna | Typ | Null | Klucz / ograniczenia |
|---|---|---|---|
| id | INTEGER | nie | PK |
| ts | DATETIME | nie | INDEX |
| user_id | INTEGER | tak | FK → users.id |
| action | VARCHAR(50) | nie |  |
| entity | VARCHAR(50) | nie |  |
| entity_id | INTEGER | tak | INDEX |
| project_id | INTEGER | tak | INDEX |
| detail | JSON | nie |  |

### `materials`

| Kolumna | Typ | Null | Klucz / ograniczenia |
|---|---|---|---|
| id | INTEGER | nie | PK |
| code | VARCHAR(50) | nie | UNIQUE |
| name | VARCHAR(300) | nie | INDEX |
| category_id | INTEGER | tak | FK → material_categories.id |
| unit | VARCHAR(20) | nie |  |
| manufacturer_id | INTEGER | tak | FK → manufacturers.id |
| catalog_no | VARCHAR(100) | nie |  |
| ean | VARCHAR(20) | nie |  |
| image_url | VARCHAR(500) | nie |  |
| vat_rate | NUMERIC(8, 4) | nie |  |
| attributes | JSON | nie |  |
| modules | NUMERIC(8, 4) | tak |  |
| description | TEXT | nie |  |
| archived | BOOLEAN | nie |  |
| is_demo | BOOLEAN | nie |  |
| created_at | DATETIME | nie |  |
| updated_at | DATETIME | nie |  |

### `projects`

| Kolumna | Typ | Null | Klucz / ograniczenia |
|---|---|---|---|
| id | INTEGER | nie | PK |
| number | VARCHAR(50) | nie | UNIQUE, INDEX |
| name | VARCHAR(300) | nie | INDEX |
| client_id | INTEGER | tak | FK → clients.id |
| investment_address | TEXT | nie |  |
| object_type | VARCHAR(100) | nie |  |
| installation_type | VARCHAR(200) | nie |  |
| area_m2 | NUMERIC(14, 4) | tak |  |
| floors | INTEGER | tak |  |
| country | VARCHAR(2) | nie |  |
| currency | VARCHAR(3) | nie |  |
| vat_rate | NUMERIC(8, 4) | nie |  |
| deadline | DATE | tak |  |
| status | VARCHAR(20) | nie |  |
| responsible_id | INTEGER | tak | FK → users.id |
| notes | TEXT | nie |  |
| method | VARCHAR(20) | nie |  |
| lump_sum_net | NUMERIC(14, 2) | tak |  |
| surcharges | JSON | nie |  |
| level_factors | JSON | nie |  |
| condition_factors | JSON | nie |  |
| default_level | VARCHAR(50) | nie |  |
| conditions | JSON | nie |  |
| crew_size | INTEGER | nie |  |
| hours_per_day | NUMERIC(8, 4) | nie |  |
| productivity | NUMERIC(8, 4) | nie |  |
| deadline_days | NUMERIC(8, 4) | tak |  |
| preferred_supplier_id | INTEGER | tak | FK → suppliers.id |
| offer_language | VARCHAR(2) | nie |  |
| execution_time | VARCHAR(200) | nie |  |
| payment_terms | TEXT | tak |  |
| warranty_terms | TEXT | tak |  |
| exclusions | TEXT | tak |  |
| offer_notes | TEXT | nie |  |
| scope_description | TEXT | nie |  |
| variant_group | VARCHAR(50) | tak | INDEX |
| variant_name | VARCHAR(100) | nie |  |
| based_on_id | INTEGER | tak | FK → projects.id |
| total_net | NUMERIC(14, 2) | nie |  |
| total_gross | NUMERIC(14, 2) | nie |  |
| total_cost | NUMERIC(14, 2) | nie |  |
| total_margin | NUMERIC(14, 2) | nie |  |
| total_hours | NUMERIC(14, 4) | nie |  |
| deleted_at | DATETIME | tak |  |
| is_demo | BOOLEAN | nie |  |
| created_at | DATETIME | nie |  |
| updated_at | DATETIME | nie |  |

### `assembly_materials`

| Kolumna | Typ | Null | Klucz / ograniczenia |
|---|---|---|---|
| id | INTEGER | nie | PK |
| assembly_id | INTEGER | nie | FK → assemblies.id ON DELETE CASCADE |
| material_id | INTEGER | nie | FK → materials.id |
| quantity | NUMERIC(14, 4) | nie |  |
| waste_pct | NUMERIC(8, 4) | nie |  |
| sort | INTEGER | nie |  |

### `material_prices`

| Kolumna | Typ | Null | Klucz / ograniczenia |
|---|---|---|---|
| id | INTEGER | nie | PK |
| material_id | INTEGER | nie | FK → materials.id ON DELETE CASCADE, INDEX |
| supplier_id | INTEGER | nie | FK → suppliers.id |
| currency | VARCHAR(3) | nie |  |
| list_price | NUMERIC(14, 4) | tak |  |
| purchase_price | NUMERIC(14, 4) | nie |  |
| sell_price | NUMERIC(14, 4) | tak |  |
| valid_from | DATETIME | nie |  |
| source | VARCHAR(50) | nie |  |
| is_demo | BOOLEAN | nie |  |
| note | VARCHAR(300) | nie |  |

### `project_sections`

| Kolumna | Typ | Null | Klucz / ograniczenia |
|---|---|---|---|
| id | INTEGER | nie | PK |
| project_id | INTEGER | nie | FK → projects.id ON DELETE CASCADE, INDEX |
| name | VARCHAR(300) | nie |  |
| sort | INTEGER | nie |  |
| difficulty_level | VARCHAR(50) | tak |  |
| conditions | JSON | nie |  |

### `project_versions`

| Kolumna | Typ | Null | Klucz / ograniczenia |
|---|---|---|---|
| id | INTEGER | nie | PK |
| project_id | INTEGER | nie | FK → projects.id ON DELETE CASCADE, INDEX |
| number | INTEGER | nie |  |
| label | VARCHAR(200) | nie |  |
| created_at | DATETIME | nie |  |
| created_by | INTEGER | tak | FK → users.id |
| data | JSON | nie |  |
| totals | JSON | nie |  |

UNIQUE (project_id, number)

### `estimate_items`

| Kolumna | Typ | Null | Klucz / ograniczenia |
|---|---|---|---|
| id | INTEGER | nie | PK |
| section_id | INTEGER | nie | FK → project_sections.id ON DELETE CASCADE, INDEX |
| sort | INTEGER | nie |  |
| name | VARCHAR(300) | nie |  |
| unit | VARCHAR(20) | nie |  |
| quantity | NUMERIC(14, 4) | nie |  |
| quantity_formula | VARCHAR(200) | nie |  |
| pricing_mode | VARCHAR(20) | nie |  |
| fixed_unit_price | NUMERIC(14, 2) | tak |  |
| difficulty_level | VARCHAR(50) | tak |  |
| conditions | JSON | nie |  |
| inherit_conditions | BOOLEAN | nie |  |
| source_type | VARCHAR(20) | nie |  |
| source_id | INTEGER | tak |  |
| source_code | VARCHAR(50) | nie |  |
| source_version | INTEGER | tak |  |
| description | TEXT | nie |  |
| notes | TEXT | nie |  |
| building | VARCHAR(100) | nie |  |
| floor | VARCHAR(100) | nie |  |
| room | VARCHAR(100) | nie |  |
| stage | VARCHAR(100) | nie |  |
| drawing | VARCHAR(100) | nie |  |
| created_at | DATETIME | nie |  |
| updated_at | DATETIME | nie |  |

### `offers`

| Kolumna | Typ | Null | Klucz / ograniczenia |
|---|---|---|---|
| id | INTEGER | nie | PK |
| project_id | INTEGER | nie | FK → projects.id ON DELETE CASCADE, INDEX |
| version_id | INTEGER | nie | FK → project_versions.id |
| number | VARCHAR(80) | nie |  |
| kind | VARCHAR(20) | nie |  |
| language | VARCHAR(2) | nie |  |
| currency | VARCHAR(3) | nie |  |
| issued_at | DATETIME | nie |  |
| valid_until | DATE | tak |  |
| net | NUMERIC(14, 2) | nie |  |
| gross | NUMERIC(14, 2) | nie |  |
| created_by | INTEGER | tak | FK → users.id |

### `item_components`

| Kolumna | Typ | Null | Klucz / ograniczenia |
|---|---|---|---|
| id | INTEGER | nie | PK |
| item_id | INTEGER | nie | FK → estimate_items.id ON DELETE CASCADE, INDEX |
| sort | INTEGER | nie |  |
| kind | VARCHAR(20) | nie |  |
| name | VARCHAR(300) | nie |  |
| unit | VARCHAR(20) | nie |  |
| qty_per_unit | NUMERIC(14, 4) | nie |  |
| waste_pct | NUMERIC(8, 4) | nie |  |
| unit_cost | NUMERIC(14, 4) | nie |  |
| price_missing | BOOLEAN | nie |  |
| price_date | DATETIME | tak |  |
| supplier_name | VARCHAR(200) | nie |  |
| price_is_demo | BOOLEAN | nie |  |
| material_id | INTEGER | tak | FK → materials.id ON DELETE SET NULL |
| catalog_no | VARCHAR(100) | nie |  |
| labor_norm_id | INTEGER | tak | FK → labor_norms.id ON DELETE SET NULL |
| norm_hours | NUMERIC(14, 4) | nie |  |
| hours_by_level | JSON | nie |  |
| trade_name | VARCHAR(100) | nie |  |
| cost_component | VARCHAR(1) | nie |  |

## Relacje (skrót)

```
clients 1─* projects *─1 users(responsible)
projects 1─* project_sections 1─* estimate_items 1─* item_components (snapshot cen/norm)
projects 1─* project_versions 1─* offers
materials 1─* material_prices *─1 suppliers
assemblies 1─* assembly_materials/assembly_labor/assembly_equipment
item_components.material_id / labor_norm_id → tylko pochodzenie (ON DELETE SET NULL)
audit_log.project_id – bez FK (wpisy przeżywają usunięcie)
```
