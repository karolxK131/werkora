# API_DOCUMENTATION – Wyceny Elektryczne API

> Wygenerowano automatycznie ze schematu OpenAPI aplikacji (FastAPI) w wersji z archiwum `wyceny-mvp.tar.gz`, 2026-12-05. Interaktywna dokumentacja działa pod `/docs` (Swagger) i `/redoc` uruchomionej aplikacji.

## Zasady ogólne

- Prefiks: `/api`. Format: JSON; kwoty i ilości jako **tekst dziesiętny** (np. `"27725.08"`), aby nie tracić precyzji.
- Uwierzytelnianie: `POST /api/auth/login` (formularz `username`, `password`) zwraca `access_token` (JWT HS256, domyślnie 12 h). Kolejne wywołania: nagłówek `Authorization: Bearer <token>`.
- Role: `viewer` (odczyt), `estimator` (edycja), `admin` (użytkownicy, ustawienia firmy, kopia, dziennik). Kolumna „Uprawnienia” poniżej wynika z zależności w kodzie.
- Błędy: `{"detail": "komunikat"}`; 401 brak/wygasła sesja, 403 brak uprawnień, 404 brak obiektu, 409 konflikt, 422 walidacja.
- Większość operacji edycji projektu zwraca **pełny stan projektu z wynikiem kalkulacji** (`calculation`).
- Brak wersjonowania API (`/v1`) i paginacji poza `/materials` (`limit`, `offset`) i `/offers` (`limit`). Zob. MASTER_AUDIT.md.

## Endpointy

### auth

| Metoda | Ścieżka | Uprawnienia | Opis |
|---|---|---|---|
| POST | `/api/auth/login` | publiczny |  |
| GET | `/api/auth/me` | zalogowany |  |
| POST | `/api/auth/change-password` | zalogowany |  |
| GET | `/api/auth/users` | zalogowany |  |
| POST | `/api/auth/users` | admin |  |
| PUT | `/api/auth/users/{uid}` | admin |  |

### ustawienia

| Metoda | Ścieżka | Uprawnienia | Opis |
|---|---|---|---|
| GET | `/api/surcharge-presets` | zalogowany |  |
| GET | `/api/settings/company` | zalogowany |  |
| PUT | `/api/settings/company` | admin |  |
| POST | `/api/settings/company/logo` | admin |  |
| GET | `/api/settings/company/logo` | publiczny |  |
| GET | `/api/markets` | zalogowany |  |
| GET | `/api/difficulty-factors` | zalogowany |  |
| PUT | `/api/difficulty-factors/{code}` | admin, estimator |  |
| DELETE | `/api/difficulty-factors/{code}` | admin, estimator |  |
| GET | `/api/labor-trades` | zalogowany |  |
| POST | `/api/labor-trades` | admin, estimator |  |
| PUT | `/api/labor-trades/{tid}` | admin, estimator |  |
| GET | `/api/clients` | zalogowany |  |
| POST | `/api/clients` | admin, estimator |  |
| PUT | `/api/clients/{cid}` | admin, estimator |  |
| DELETE | `/api/clients/{cid}` | admin, estimator |  |
| GET | `/api/suppliers` | zalogowany |  |
| POST | `/api/suppliers` | admin, estimator |  |
| PUT | `/api/suppliers/{sid}` | admin, estimator |  |
| GET | `/api/templates` | zalogowany |  |
| POST | `/api/templates` | admin, estimator |  |
| PUT | `/api/templates/{tid}` | admin, estimator |  |
| DELETE | `/api/templates/{tid}` | admin, estimator |  |

### materiały

| Metoda | Ścieżka | Uprawnienia | Opis |
|---|---|---|---|
| GET | `/api/material-categories` | zalogowany |  |
| POST | `/api/material-categories` | admin, estimator |  |
| GET | `/api/manufacturers` | zalogowany |  |
| GET | `/api/materials` | zalogowany |  |
| GET | `/api/materials/{mid}` | zalogowany |  |
| POST | `/api/materials` | admin, estimator |  |
| PUT | `/api/materials/{mid}` | admin, estimator |  |
| POST | `/api/materials/{mid}/archive` | admin, estimator |  |
| DELETE | `/api/materials/{mid}` | admin, estimator |  |
| POST | `/api/materials/{mid}/prices` | admin, estimator |  |
| POST | `/api/materials/import` | admin, estimator | Import materiałów i cennika z CSV/XLSX. Kolumny: patrz /api/materials/import-template. |
| GET | `/api/materials/export/{fmt}` | zalogowany |  |
| GET | `/api/materials-import-template` | zalogowany |  |

### biblioteki

| Metoda | Ścieżka | Uprawnienia | Opis |
|---|---|---|---|
| GET | `/api/labor-norms` | zalogowany |  |
| POST | `/api/labor-norms` | admin, estimator |  |
| PUT | `/api/labor-norms/{nid}` | admin, estimator |  |
| POST | `/api/labor-norms/{nid}/archive` | admin, estimator |  |
| GET | `/api/assemblies` | zalogowany |  |
| GET | `/api/assemblies/{aid}` | zalogowany |  |
| POST | `/api/assemblies` | admin, estimator |  |
| PUT | `/api/assemblies/{aid}` | admin, estimator | Zmiana zestawu zwiększa jego wersję. Projekty mają własne kopie i NIE są zmieniane. |
| POST | `/api/assemblies/{aid}/duplicate` | admin, estimator |  |
| POST | `/api/assemblies/{aid}/archive` | admin, estimator |  |
| GET | `/api/assemblies/{aid}/usage` | zalogowany |  |
| GET | `/api/assemblies/{aid}/preview` | zalogowany | Koszt materiałów, robocizny i cena sprzedaży zestawu wg aktualnych cen i domyślnych narzutów. |

### projekty

| Metoda | Ścieżka | Uprawnienia | Opis |
|---|---|---|---|
| GET | `/api/projects` | zalogowany |  |
| POST | `/api/projects` | admin, estimator |  |
| GET | `/api/projects/{pid}` | zalogowany |  |
| PATCH | `/api/projects/{pid}` | admin, estimator |  |
| POST | `/api/projects/{pid}/status` | admin, estimator |  |
| DELETE | `/api/projects/{pid}` | admin, estimator | Usunięcie miękkie – projekt trafia do kosza i można go przywrócić. |
| POST | `/api/projects/{pid}/restore` | admin, estimator |  |
| POST | `/api/projects/{pid}/duplicate` | admin, estimator |  |
| GET | `/api/projects/{pid}/variants` | zalogowany |  |
| POST | `/api/projects/{pid}/sections` | admin, estimator |  |
| PUT | `/api/sections/{sid}` | admin, estimator |  |
| DELETE | `/api/sections/{sid}` | admin, estimator |  |
| POST | `/api/projects/{pid}/sections/reorder` | admin, estimator |  |
| POST | `/api/projects/{pid}/items` | admin, estimator |  |
| PATCH | `/api/items/{iid}` | admin, estimator |  |
| DELETE | `/api/items/{iid}` | admin, estimator |  |
| POST | `/api/projects/{pid}/copy-items` | admin, estimator |  |
| POST | `/api/items/{iid}/components` | admin, estimator |  |
| PATCH | `/api/components/{cid}` | admin, estimator |  |
| DELETE | `/api/components/{cid}` | admin, estimator |  |
| POST | `/api/projects/{pid}/refresh-prices` | admin, estimator | Świadoma aktualizacja cen z bazy. Przed zmianą zapisywana jest wersja (można wrócić). |
| POST | `/api/projects/{pid}/versions` | admin, estimator |  |
| GET | `/api/versions/{vid}` | zalogowany |  |
| POST | `/api/versions/{vid}/restore` | admin, estimator |  |
| GET | `/api/projects/{pid}/compare` | zalogowany | Porównanie dwóch wersji (id wersji lub 'current'). |
| GET | `/api/projects/{pid}/history` | zalogowany |  |
| POST | `/api/projects/{pid}/cable-calculator` | zalogowany |  |
| POST | `/api/projects/{pid}/switchboard-calculator` | zalogowany |  |
| GET | `/api/project-statuses` | zalogowany |  |

### oferty

| Metoda | Ścieżka | Uprawnienia | Opis |
|---|---|---|---|
| POST | `/api/projects/{pid}/offers` | admin, estimator | Tworzy ofertę: zapisuje wersję projektu (stan zamrożony) i generuje PDF. |
| GET | `/api/offers` | zalogowany |  |
| GET | `/api/offers/{oid}/pdf` | zalogowany | Ponowne pobranie oferty – zawsze z zamrożonej wersji, więc treść się nie zmienia. |
| GET | `/api/projects/{pid}/export/xlsx` | zalogowany |  |
| GET | `/api/dashboard` | zalogowany |  |
| GET | `/api/admin/backup` | admin | Eksport wszystkich danych do JSON (bez haseł). Pełny backup bazy: pg_dump (README). |
| GET | `/api/admin/audit` | admin |  |

### inne

| Metoda | Ścieżka | Uprawnienia | Opis |
|---|---|---|---|
| GET | `/api/health` | publiczny |  |

## Schematy wejściowe (body)

Pełne schematy: `/openapi.json`. Najważniejsze:

- **AsmEquipmentIn**: `name`*, `unit`, `quantity`*, `unit_cost`, `currency`
- **AsmLaborIn**: `labor_norm_id`*, `quantity`
- **AsmMaterialIn**: `material_id`*, `quantity`*, `waste_pct`
- **AssemblyIn**: `code`*, `name`*, `category`, `unit`, `description`, `tools`, `materials`, `labor`, `equipment`
- **CableIn**: `section_id`, `add_to_project`, `name`, `cable_material_id`, `route_length`*, `runs`, `points`, `drop_per_point`, `branches`, `branch_length`, `end_allowance`, `reserve_pct`, `method`, `conduit_material_id`, `tray_material_id`, `fixing_material_id`, `fixing_spacing`, `conduit_reserve_pct`, `cable_labor_norm_id`, `route_labor_norm_id`
- **CategoryIn**: `name`*, `parent_id`
- **ClientIn**: `name`*, `contact_person`, `email`, `phone`, `address`, `tax_id`, `notes`
- **ClientInline**: `name`*, `contact_person`, `email`, `phone`, `address`, `tax_id`
- **CompanyIn**: `name`, `address`, `tax_id`, `email`, `phone`, `website`, `bank_account`, `offer_color`, `offer_validity_days`, `payment_terms`, `warranty_terms`, `exclusions`, `offer_footer`, `signature_name`, `project_number_prefix`, `default_surcharges`, `crew_size`, `hours_per_day`
- **ComponentIn**: `kind`*, `material_id`, `labor_norm_id`, `name`, `unit`, `qty_per_unit`, `waste_pct`, `unit_cost`, `norm_hours`, `cost_component`
- **ComponentUpdate**: `name`, `unit`, `qty_per_unit`, `waste_pct`, `unit_cost`, `norm_hours`, `hours_by_level`, `cost_component`
- **CopyItemsIn**: `item_ids`*, `target_project_id`*, `target_section_name`
- **DuplicateIn**: `name`, `variant_name`
- **FactorIn**: `code`*, `name`*, `kind`*, `multiplier`*, `sort`
- **ItemCreate**: `section_id`*, `source_type`*, `source_id`, `quantity`, `quantity_formula`, `name`, `unit`, `unit_cost`, `labor_hours`, `fixed_unit_price`, `room`, `floor`, `building`, `stage`
- **ItemUpdate**: `name`, `unit`, `quantity`, `quantity_formula`, `pricing_mode`, `fixed_unit_price`, `difficulty_level`, `conditions`, `inherit_conditions`, `description`, `notes`, `building`, `floor`, `room`, `stage`, `drawing`, `section_id`, `sort`
- **LaborNormIn**: `code`*, `name`*, `category`, `unit`, `norm_hours`*, `hours_difficult`, `hours_very_difficult`, `trade_name`, `conditions_note`, `reference`
- **MaterialIn**: `code`*, `name`*, `category_id`, `unit`, `manufacturer`, `catalog_no`, `ean`, `image_url`, `vat_rate`, `attributes`, `modules`, `description`
- **OfferIn**: `kind`, `language`, `reveal_breakdown`, `include_variants`, `mark_sent`
- **PasswordChange**: `old_password`*, `new_password`*
- **PriceIn**: `supplier_id`*, `currency`*, `list_price`, `purchase_price`, `sell_price`, `note`
- **ProjectCreate**: `name`*, `client_id`, `new_client`, `country`, `object_type`, `installation_type`, `investment_address`, `area_m2`, `floors`, `deadline`, `notes`, `start`, `template_id`, `source_project_id`, `template_scale`
- **ProjectUpdate**: `name`, `client_id`, `investment_address`, `object_type`, `installation_type`, `area_m2`, `floors`, `vat_rate`, `deadline`, `responsible_id`, `notes`, `method`, `lump_sum_net`, `surcharges`, `level_factors`, `condition_factors`, `default_level`, `conditions`, `crew_size`, `hours_per_day`, `productivity`, `deadline_days`, `preferred_supplier_id`, `offer_language`, `execution_time`, `payment_terms`, `warranty_terms`, `exclusions`, `offer_notes`, `scope_description`, `variant_name`
- **RefreshIn**: `item_ids`
- **ReorderIn**: `ids`*
- **SectionIn**: `name`*, `difficulty_level`, `conditions`
- **StatusIn**: `status`*
- **SupplierIn**: `name`*, `contact`, `email`, `phone`, `country`, `currency`, `discount_pct`, `terms`, `active`
- **SurchargeIn**: `code`*, `name`*, `pct`*, `base`*, `kind`, `enabled`
- **SwbDeviceIn**: `material_id`*, `quantity`*, `modules`
- **SwitchboardIn**: `section_id`, `add_to_project`, `name`, `enclosure_material_id`, `rows`*, `modules_per_row`*, `reserve_pct`, `devices`*, `accessories`, `enclosure_labor_norm_id`, `device_labor_norm_id`
- **TemplateIn**: `name`*, `object_type`, `area_m2`, `description`, `sections`*
- **TemplateItemIn**: `assembly`*, `quantity`*
- **TemplateSectionIn**: `name`*, `items`
- **TradeIn**: `name`*, `market`*, `currency`*, `hourly_rate`*
- **UserIn**: `email`*, `name`*, `role`*, `password`, `active`
- **VersionIn**: `label`

`*` – pole wymagane.

## Znane rozbieżności między opisem a działaniem (stan 2026-12-05)

- `GET /api/offers/{oid}/pdf` – opis mówi, że treść się nie zmienia. W rzeczywistości PDF jest renderowany od nowa z bieżących ustawień firmy i bez opcji użytych przy tworzeniu (MASTER_AUDIT H-01). Parametr `reveal_breakdown=true` działa dla każdej zalogowanej roli (H-02).
- `GET /api/dashboard` – kwoty `offers_value`, `accepted_value`, `estimated_revenue`, `estimated_margin` sumują projekty we wszystkich walutach (H-03).
- `PATCH /api/items/{iid}` z polem `section_id` – przeniesienie zapisuje się w bazie, ale odpowiedź nie zawiera przeniesionej pozycji (M-03).
- Daty na SQLite zwracane bez strefy czasowej, choć oznaczają UTC (M-05).
- `POST /api/admin/restore` nie istnieje: kopia z `/api/admin/backup` nie ma funkcji odtwarzania (C-02).
