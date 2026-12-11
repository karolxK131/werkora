"""Row-Level Security dla danych firm (etap 3b, E3-04) – tylko PostgreSQL

Revision ID: f3b4c5d6e7a8
Revises: e3a1f0c2b7d9
Create Date: 2026-12-05 21:00:00

Druga, niezależna od aplikacji warstwa izolacji firm. Każda tabela z tenant_id dostaje:

* ENABLE + FORCE ROW LEVEL SECURITY (FORCE = polityka obowiązuje także właściciela tabel,
  o ile nie ma atrybutu BYPASSRLS ani SUPERUSER),
* politykę ``tenant_isolation``: wiersz jest widoczny i zapisywalny tylko wtedy, gdy jego tenant_id
  jest równy ustawieniu sesji ``app.tenant_id`` (ustawia je aplikacja przez ``set_config(..., true)``
  na początku każdej transakcji, app/tenancy.py). Brak ustawienia = brak wierszy (nie: wszystkie).

audit_log: tenant_id IS NOT DISTINCT FROM ustawienie – wpisy firmy widzi tylko ta firma, a zdarzenia
konta bez firmy (np. nieudane logowanie) są zapisywane i widoczne wyłącznie w kontekście bez firmy.

Tabele globalne bez RLS (świadomie): users, tenants, tenant_members, markets, alembic_version,
migration_runs – patrz docs/TENANCY_AND_AUTH.md.

Na SQLite (instalacja lokalna, jedna firma) rewizja nic nie zmienia.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "f3b4c5d6e7a8"
down_revision: Union[str, Sequence[str], None] = "e3a1f0c2b7d9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TENANT_TABLES = [
    "company_settings", "clients", "suppliers", "manufacturers", "material_categories", "materials",
    "material_prices", "labor_trades", "labor_norms", "difficulty_factors", "assemblies", "assembly_materials",
    "assembly_labor", "assembly_equipment", "projects", "project_sections", "estimate_items", "item_components",
    "project_versions", "offers", "project_templates",
]
CURRENT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"
POLICY = "tenant_isolation"


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for t in TENANT_TABLES:
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {t} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY {POLICY} ON {t} USING (tenant_id = {CURRENT}) "
                   f"WITH CHECK (tenant_id = {CURRENT})")
    op.execute("ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE audit_log FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY {POLICY} ON audit_log USING (tenant_id IS NOT DISTINCT FROM {CURRENT}) "
               f"WITH CHECK (tenant_id IS NOT DISTINCT FROM {CURRENT})")


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for t in TENANT_TABLES + ["audit_log"]:
        op.execute(f"DROP POLICY IF EXISTS {POLICY} ON {t}")
        op.execute(f"ALTER TABLE {t} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {t} DISABLE ROW LEVEL SECURITY")
