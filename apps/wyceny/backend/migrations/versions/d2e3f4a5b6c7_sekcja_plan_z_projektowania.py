"""Sekcja zlecenia pamięta plan z Projektowania, z którego powstała (decyzja D-W8)

Revision ID: d2e3f4a5b6c7
Revises: c7d8e9f0a1b2
Create Date: 2026-12-16 13:00:00

``project_sections.source_plan_uid`` – identyfikator planu z Projektowania (uid projektu .planer). Ponowne „Do Wycen”
tego samego planu do tego samego zlecenia zastępuje pozycje tej sekcji zamiast dodawać nową.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d2e3f4a5b6c7"
down_revision: Union[str, Sequence[str], None] = "c7d8e9f0a1b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("project_sections") as b:
        b.add_column(sa.Column("source_plan_uid", sa.Uuid(), nullable=True))
        b.create_index("ix_project_sections_source_plan_uid", ["source_plan_uid"])


def downgrade() -> None:
    with op.batch_alter_table("project_sections") as b:
        b.drop_index("ix_project_sections_source_plan_uid")
        b.drop_column("source_plan_uid")
