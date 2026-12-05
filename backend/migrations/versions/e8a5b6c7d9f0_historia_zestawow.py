"""Historia składu zestawów (etap 5b, E5-04)

Revision ID: e8a5b6c7d9f0
Revises: d7f4a5b6c8e9
Create Date: 2026-12-06 01:00:00

Tabela assembly_versions (dane firmy – w PostgreSQL RLS + FORCE). Tylko dodaje; bieżący skład zestawu
utrwalany jest przy pierwszej zmianie po aktualizacji (zawartość wersji bieżącej jest wtedy dokładnie znana).
Zapisana wersja jest niezmienna także w bazie (wyzwalacz; funkcja wyceny_immutable() z d7f4a5b6c8e9).
SQL wyzwalaczy skopiowany tutaj celowo – migracja nie importuje kodu aplikacji.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e8a5b6c7d9f0"
down_revision: Union[str, Sequence[str], None] = "d7f4a5b6c8e9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Funkcja z d7f4a5b6c8e9 czytała OLD.status, czego PL/pgSQL nie skraca dla tabel bez tej kolumny – stąd
# wersja bez odczytu kolumn (warunek dla project_versions jest w klauzuli WHEN jego wyzwalacza).
PG_FN = """
CREATE OR REPLACE FUNCTION wyceny_immutable() RETURNS trigger AS $$
BEGIN
  RAISE EXCEPTION 'wyceny: % w tabeli % jest niedozwolone (dane niezmienne)', TG_OP, TG_TABLE_NAME
    USING ERRCODE = 'restrict_violation';
END $$ LANGUAGE plpgsql
"""

CURRENT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.create_table(
        "assembly_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("assembly_id", sa.Integer(), sa.ForeignKey("assemblies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("data", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.UniqueConstraint("assembly_id", "version", name="uq_assembly_versions_assembly_version"),
    )
    op.create_index("ix_assembly_versions_tenant_id", "assembly_versions", ["tenant_id"])
    op.create_index("ix_assembly_versions_assembly_id", "assembly_versions", ["assembly_id"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE assembly_versions ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE assembly_versions FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant_isolation ON assembly_versions USING (tenant_id = {CURRENT}) "
                   f"WITH CHECK (tenant_id = {CURRENT})")
        op.execute(PG_FN)
        op.execute("CREATE TRIGGER trg_assembly_versions_immutable BEFORE UPDATE OR DELETE ON assembly_versions "
                   "FOR EACH ROW EXECUTE FUNCTION wyceny_immutable()")
    else:
        op.execute("CREATE TRIGGER trg_assembly_versions_no_update BEFORE UPDATE ON assembly_versions "
                   "BEGIN SELECT RAISE(ABORT, 'wyceny: zmiana zapisanej wersji zestawu jest niedozwolona'); END")
        op.execute("CREATE TRIGGER trg_assembly_versions_no_delete BEFORE DELETE ON assembly_versions "
                   "BEGIN SELECT RAISE(ABORT, 'wyceny: usunięcie zapisanej wersji zestawu jest niedozwolone'); END")


def downgrade() -> None:
    op.drop_index("ix_assembly_versions_assembly_id", table_name="assembly_versions")
    op.drop_index("ix_assembly_versions_tenant_id", table_name="assembly_versions")
    op.drop_table("assembly_versions")
