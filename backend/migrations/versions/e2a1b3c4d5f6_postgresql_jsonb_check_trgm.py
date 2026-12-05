"""PostgreSQL: JSONB, ograniczenia CHECK, unikalny numer oferty, indeksy pg_trgm (etap 2, E2-01)

Revision ID: e2a1b3c4d5f6
Revises: c87f11fb4c82
Create Date: 2026-12-05 16:10:00

Zasady:
* SQLite (instalacja lokalna, P-2): tylko unikalny numer oferty. Typy JSON, CHECK i indeksy
  wyszukiwania dotyczą wyłącznie PostgreSQL; w SQLite te same granice pilnuje API (app/limits.py).
* Przed dodaniem ograniczeń migracja sprawdza dane. Jeśli jakiś wiersz je narusza, migracja
  zatrzymuje się z listą wierszy i niczego nie zmienia (dane nie są poprawiane po cichu).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e2a1b3c4d5f6"
down_revision: Union[str, Sequence[str], None] = "c87f11fb4c82"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSON_COLUMNS = [
    ("audit_log", "detail"), ("company_settings", "default_surcharges"), ("estimate_items", "conditions"),
    ("item_components", "hours_by_level"), ("markets", "vat_rates"), ("materials", "attributes"),
    ("project_sections", "conditions"), ("project_templates", "data"), ("project_versions", "data"),
    ("project_versions", "totals"), ("projects", "condition_factors"), ("projects", "conditions"),
    ("projects", "level_factors"), ("projects", "surcharges"),
]

# (tabela, nazwa, warunek) – zgodne z app/models.py i walidacją API (app/limits.py)
CHECKS = [
    ("labor_trades", "ck_labor_trades_hourly_rate", "hourly_rate >= 0"),
    ("material_prices", "ck_material_prices_purchase_price", "purchase_price >= 0"),
    ("material_prices", "ck_material_prices_list_price", "list_price >= 0"),
    ("material_prices", "ck_material_prices_sell_price", "sell_price >= 0"),
    ("difficulty_factors", "ck_difficulty_factors_multiplier", "multiplier > 0"),
    ("projects", "ck_projects_vat_rate", "vat_rate >= 0 AND vat_rate <= 100"),
    ("projects", "ck_projects_lump_sum_net", "lump_sum_net >= 0"),
    ("projects", "ck_projects_hours_per_day", "hours_per_day > 0"),
    ("projects", "ck_projects_productivity", "productivity > 0"),
    ("estimate_items", "ck_estimate_items_quantity", "quantity >= 0"),
    ("estimate_items", "ck_estimate_items_fixed_unit_price", "fixed_unit_price >= 0"),
    ("item_components", "ck_item_components_qty_per_unit", "qty_per_unit >= 0"),
    ("item_components", "ck_item_components_waste_pct", "waste_pct >= 0"),
    ("item_components", "ck_item_components_unit_cost", "unit_cost >= 0"),
    ("item_components", "ck_item_components_norm_hours", "norm_hours >= 0"),
]

# Indeksy trigramowe pod wyszukiwanie ILIKE '%...%'. Prefiks ix_trgm_ jest pomijany przez
# `alembic check` (migrations/env.py), bo nie da się ich opisać w modelu niezależnie od bazy.
TRGM = [
    ("materials", ["name", "code", "catalog_no", "ean"]),
    ("labor_norms", ["name", "code"]),
    ("assemblies", ["name", "code"]),
    ("clients", ["name"]),
]


def _stop_if_rows(bind, sql: str, what: str) -> None:
    rows = bind.execute(sa.text(sql)).fetchmany(20)
    if rows:
        raise RuntimeError(
            f"Migracja e2a1b3c4d5f6 zatrzymana: {what}. Przykładowe wiersze: {[tuple(r) for r in rows]}. "
            "Dane nie zostały zmienione. Popraw je (albo odtwórz kopię) i uruchom migrację ponownie.")


def upgrade() -> None:
    bind = op.get_bind()
    _stop_if_rows(bind, "SELECT number, COUNT(*) FROM offers GROUP BY number HAVING COUNT(*) > 1",
                  "powtórzone numery ofert")
    with op.batch_alter_table("offers") as batch_op:
        batch_op.create_unique_constraint("uq_offers_number", ["number"])

    if bind.dialect.name != "postgresql":
        return

    for table, column in JSON_COLUMNS:
        op.execute(f'ALTER TABLE {table} ALTER COLUMN "{column}" TYPE JSONB USING "{column}"::jsonb')

    for table, name, cond in CHECKS:
        _stop_if_rows(bind, f"SELECT id FROM {table} WHERE NOT ({cond})" if table != "difficulty_factors"
                      else f"SELECT code FROM {table} WHERE NOT ({cond})", f"{table}: naruszony warunek {cond}")
        op.create_check_constraint(name, table, cond)

    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    for table, cols in TRGM:
        for col in cols:
            op.execute(f"CREATE INDEX IF NOT EXISTS ix_trgm_{table}_{col} ON {table} USING gin ({col} gin_trgm_ops)")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table, cols in TRGM:
            for col in cols:
                op.execute(f"DROP INDEX IF EXISTS ix_trgm_{table}_{col}")
        for table, name, _ in CHECKS:
            op.drop_constraint(name, table, type_="check")
        for table, column in JSON_COLUMNS:
            op.execute(f'ALTER TABLE {table} ALTER COLUMN "{column}" TYPE JSON USING "{column}"::json')
    with op.batch_alter_table("offers") as batch_op:
        batch_op.drop_constraint("uq_offers_number", type_="unique")
