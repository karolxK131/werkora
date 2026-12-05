"""Historia zmian ustawień wpływających na wyceny (etap 5b, E5-07)

Revision ID: f9b6c7d8e0a1
Revises: e8a5b6c7d9f0
Create Date: 2026-12-06 02:00:00

Tabela settings_changes (dane firmy – w PostgreSQL RLS + FORCE), niezmienna także w bazie (wyzwalacz).
Tylko dodaje. Historia zaczyna się od aktualizacji – wcześniejsze zmiany są tylko w audit_log.
SQL wyzwalaczy skopiowany tutaj celowo – migracja nie importuje kodu aplikacji.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "f9b6c7d8e0a1"
down_revision: Union[str, Sequence[str], None] = "e8a5b6c7d9f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CURRENT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"
JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "settings_changes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("entity", sa.String(30), nullable=False),
        sa.Column("entity_key", sa.String(100), nullable=False),
        sa.Column("label", sa.String(300), nullable=False),
        sa.Column("action", sa.String(10), nullable=False),
        sa.Column("field", sa.String(50), nullable=True),
        sa.Column("old_value", JSON, nullable=True),
        sa.Column("new_value", JSON, nullable=True),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("changed_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
    )
    op.create_index("ix_settings_changes_tenant_id", "settings_changes", ["tenant_id"])
    op.create_index("ix_settings_changes_changed_at", "settings_changes", ["changed_at"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE settings_changes ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE settings_changes FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant_isolation ON settings_changes USING (tenant_id = {CURRENT}) "
                   f"WITH CHECK (tenant_id = {CURRENT})")
        op.execute("CREATE TRIGGER trg_settings_changes_immutable BEFORE UPDATE OR DELETE ON settings_changes "
                   "FOR EACH ROW EXECUTE FUNCTION wyceny_immutable()")
    else:
        op.execute("CREATE TRIGGER trg_settings_changes_no_update BEFORE UPDATE ON settings_changes "
                   "BEGIN SELECT RAISE(ABORT, 'wyceny: zmiana historii ustawień jest niedozwolona'); END")
        op.execute("CREATE TRIGGER trg_settings_changes_no_delete BEFORE DELETE ON settings_changes "
                   "BEGIN SELECT RAISE(ABORT, 'wyceny: usunięcie historii ustawień jest niedozwolone'); END")


def downgrade() -> None:
    op.drop_index("ix_settings_changes_changed_at", table_name="settings_changes")
    op.drop_index("ix_settings_changes_tenant_id", table_name="settings_changes")
    op.drop_table("settings_changes")
