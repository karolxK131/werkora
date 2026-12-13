"""Werkora (wspólna baza, faza 5): pliki projektów Projektowania na serwerze firmy

Revision ID: d1e2f3a4b5c6
Revises: b8c2d3e4f5a6
Create Date: 2026-12-13 17:30:00

``plan_files`` – metadane pliku .planer (treść w magazynie dokumentów), rewizja do wykrywania konfliktów
między urządzeniami. Tabela firmy: RLS z FORCE (polityka tenant_isolation).

Uwaga: gałąź raportów z budowy dodaje c9d3e4f5a6b7 (też po b8c2d3e4f5a6). Kto scala drugi, ustawia
``down_revision`` swojej migracji na głowę pierwszej (jedna linia), żeby została jedna głowa.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d1e2f3a4b5c6"
down_revision: Union[str, Sequence[str], None] = "b8c2d3e4f5a6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TS = sa.DateTime(timezone=True)
CURRENT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.create_table(
        "plan_files",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("uid", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("storage_key", sa.String(200), nullable=False),
        sa.Column("updated_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("estimate_project_id", sa.Integer(), sa.ForeignKey("projects.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.UniqueConstraint("tenant_id", "uid", name="uq_plan_files_tenant_uid"),
    )
    op.create_index("ix_plan_files_tenant_id", "plan_files", ["tenant_id"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE plan_files ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE plan_files FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant_isolation ON plan_files USING (tenant_id = {CURRENT}) "
                   f"WITH CHECK (tenant_id = {CURRENT})")


def downgrade() -> None:
    op.drop_index("ix_plan_files_tenant_id", table_name="plan_files")
    op.drop_table("plan_files")
