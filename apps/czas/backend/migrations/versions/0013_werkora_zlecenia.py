"""Werkora (wspólna baza, faza 3): projekt Czasu pracy wskazuje zlecenie z Wycen

Revision ID: 0013_werkora_zlecenia
Revises: 0012_werkora_rls
"""

import sqlalchemy as sa
from alembic import op

revision = "0013_werkora_zlecenia"
down_revision = "0012_werkora_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # bez klucza obcego do public.projects: Czas pracy działa też samodzielnie (osobna baza)
    op.add_column("projects", sa.Column("estimate_project_id", sa.BigInteger(), nullable=True))
    op.create_unique_constraint("uq_projects_estimate", "projects", ["company_id", "estimate_project_id"])


def downgrade() -> None:
    op.drop_constraint("uq_projects_estimate", "projects", type_="unique")
    op.drop_column("projects", "estimate_project_id")
