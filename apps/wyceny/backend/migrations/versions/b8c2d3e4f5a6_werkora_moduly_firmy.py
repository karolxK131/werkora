"""Werkora (krok 2): moduły firmy, role w modułach, rola „member”

Revision ID: b8c2d3e4f5a6
Revises: a7b1c2d3e4f5
Create Date: 2026-12-11 21:30:00

* ``tenant_modules`` – moduły, do których firma ma dostęp (ESTIMATE = Wyceny, TIME = Czas pracy,
  PROJECTS = Projektowanie). Każda istniejąca firma dostaje aktywny moduł ESTIMATE – dla obecnych
  użytkowników Wycen nic się nie zmienia.
* ``member_module_roles`` – rola członka firmy w module Czas pracy albo Projektowanie.
* ``tenant_members.role`` dopuszcza ``member``: członek firmy bez dostępu do Wycen.

Obie nowe tabele należą do firmy: RLS z FORCE jak pozostałe dane firm (polityka tenant_isolation).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b8c2d3e4f5a6"
down_revision: Union[str, Sequence[str], None] = "a7b1c2d3e4f5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TS = sa.DateTime(timezone=True)
CURRENT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"
OLD_ROLES = "role IN ('owner', 'admin', 'estimator', 'employee')"
NEW_ROLES = "role IN ('owner', 'admin', 'estimator', 'employee', 'member')"


def _rls(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY tenant_isolation ON {table} USING (tenant_id = {CURRENT}) "
               f"WITH CHECK (tenant_id = {CURRENT})")


def upgrade() -> None:
    pg = op.get_bind().dialect.name == "postgresql"
    op.create_table(
        "tenant_modules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("module", sa.String(20), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("valid_until", TS, nullable=True),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.UniqueConstraint("tenant_id", "module", name="uq_tenant_modules_tenant_module"),
        sa.CheckConstraint("module IN ('ESTIMATE', 'TIME', 'PROJECTS')", name="ck_tenant_modules_module"),
    )
    op.create_index("ix_tenant_modules_tenant_id", "tenant_modules", ["tenant_id"])
    op.create_table(
        "member_module_roles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("module", sa.String(20), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.UniqueConstraint("tenant_id", "user_id", "module", name="uq_member_module_roles"),
        sa.CheckConstraint("module IN ('TIME', 'PROJECTS')", name="ck_member_module_roles_module"),
    )
    op.create_index("ix_member_module_roles_tenant_id", "member_module_roles", ["tenant_id"])
    op.create_index("ix_member_module_roles_user_id", "member_module_roles", ["user_id"])
    # Istniejące firmy: moduł Wyceny aktywny. Wstawienie przed włączeniem RLS (rola migracji = właściciel
    # tabel; FORCE obowiązywałby także ją).
    op.execute("INSERT INTO tenant_modules (tenant_id, module, active, created_at, updated_at) "
               "SELECT id, 'ESTIMATE', " + ("true" if pg else "1") + ", CURRENT_TIMESTAMP, CURRENT_TIMESTAMP "
               "FROM tenants")
    if pg:
        _rls("tenant_modules")
        _rls("member_module_roles")
    with op.batch_alter_table("tenant_members") as b:
        b.drop_constraint("ck_tenant_members_role", type_="check")
        b.create_check_constraint("ck_tenant_members_role", NEW_ROLES)


def downgrade() -> None:
    op.execute("UPDATE tenant_members SET role = 'employee', active = " + ("false" if op.get_bind().dialect.name == "postgresql" else "0") + " WHERE role = 'member'")
    with op.batch_alter_table("tenant_members") as b:
        b.drop_constraint("ck_tenant_members_role", type_="check")
        b.create_check_constraint("ck_tenant_members_role", OLD_ROLES)
    op.drop_table("member_module_roles")
    op.drop_table("tenant_modules")
