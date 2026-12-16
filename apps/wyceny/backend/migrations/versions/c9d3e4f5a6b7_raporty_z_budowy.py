"""Werkora: raporty z budowy (zużyty materiał i godziny pracy wysyłane z telefonu)

Revision ID: c9d3e4f5a6b7
Revises: b8c2d3e4f5a6
Create Date: 2026-12-13 11:00:00

* ``site_reports`` – raport pracownika: zlecenie (projekt), data, uwagi, sumy kosztów z chwili wysłania.
* ``site_report_materials`` – zużyte materiały (kopia nazwy, jednostki i ceny zakupu).
* ``site_report_labor`` – godziny pracy pracowników (kopia rodzaju pracy i stawki).

Wszystkie trzy tabele należą do firmy: RLS z FORCE (polityka tenant_isolation) jak pozostałe dane firm.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c9d3e4f5a6b7"
down_revision: Union[str, Sequence[str], None] = "b8c2d3e4f5a6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TS = sa.DateTime(timezone=True)
MONEY = sa.Numeric(14, 2)
PRICE = sa.Numeric(14, 4)
QTY = sa.Numeric(14, 4)
CURRENT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"
TABLES = ("site_reports", "site_report_materials", "site_report_labor")


def _rls(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY tenant_isolation ON {table} USING (tenant_id = {CURRENT}) "
               f"WITH CHECK (tenant_id = {CURRENT})")


def _tenant() -> sa.Column:
    return sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id"), nullable=False)


def upgrade() -> None:
    op.create_table(
        "site_reports",
        sa.Column("id", sa.Integer(), primary_key=True),
        _tenant(),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("report_date", sa.Date(), nullable=False),
        sa.Column("author_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("material_cost", MONEY, nullable=False),
        sa.Column("labor_cost", MONEY, nullable=False),
        sa.Column("labor_hours", QTY, nullable=False),
        sa.Column("created_at", TS, nullable=False),
    )
    op.create_index("ix_site_reports_tenant_id", "site_reports", ["tenant_id"])
    op.create_index("ix_site_reports_project_id", "site_reports", ["project_id"])
    op.create_table(
        "site_report_materials",
        sa.Column("id", sa.Integer(), primary_key=True),
        _tenant(),
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("site_reports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("material_id", sa.Integer(), sa.ForeignKey("materials.id"), nullable=True),
        sa.Column("name", sa.String(300), nullable=False),
        sa.Column("unit", sa.String(20), nullable=False),
        sa.Column("quantity", QTY, nullable=False),
        sa.Column("unit_cost", PRICE, nullable=False),
        sa.Column("price_missing", sa.Boolean(), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_site_report_materials_quantity"),
    )
    op.create_index("ix_site_report_materials_tenant_id", "site_report_materials", ["tenant_id"])
    op.create_index("ix_site_report_materials_report_id", "site_report_materials", ["report_id"])
    op.create_table(
        "site_report_labor",
        sa.Column("id", sa.Integer(), primary_key=True),
        _tenant(),
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("site_reports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("worker_name", sa.String(200), nullable=False),
        sa.Column("trade_name", sa.String(100), nullable=False),
        sa.Column("hours", QTY, nullable=False),
        sa.Column("hourly_rate", PRICE, nullable=False),
        sa.CheckConstraint("hours > 0 AND hours <= 24", name="ck_site_report_labor_hours"),
    )
    op.create_index("ix_site_report_labor_tenant_id", "site_report_labor", ["tenant_id"])
    op.create_index("ix_site_report_labor_report_id", "site_report_labor", ["report_id"])
    if op.get_bind().dialect.name == "postgresql":
        for t in TABLES:
            _rls(t)


def downgrade() -> None:
    for t in reversed(TABLES):
        op.drop_table(t)
