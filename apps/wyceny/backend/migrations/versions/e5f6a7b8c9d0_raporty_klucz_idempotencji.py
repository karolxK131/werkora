"""Raporty z budowy: klucz idempotencji z klienta (ponowna wysyłka nie tworzy duplikatu)

Revision ID: e5f6a7b8c9d0
Revises: d1e2f3a4b5c6
Create Date: 2026-12-16 09:00:00

``site_reports.client_request_id`` – losowy klucz generowany przez formularz raportu; unikalny w obrębie
(firma, autor). Puste klucze (stare raporty, inne klienty API) się nie wykluczają.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e5f6a7b8c9d0"
down_revision: Union[str, Sequence[str], None] = "d1e2f3a4b5c6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("site_reports") as b:
        b.add_column(sa.Column("client_request_id", sa.String(64), nullable=True))
        b.create_unique_constraint("uq_site_reports_request", ["tenant_id", "author_id", "client_request_id"])


def downgrade() -> None:
    with op.batch_alter_table("site_reports") as b:
        b.drop_constraint("uq_site_reports_request", type_="unique")
        b.drop_column("client_request_id")
