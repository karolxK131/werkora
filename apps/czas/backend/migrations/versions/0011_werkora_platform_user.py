"""Werkora: identyfikator konta platformy (wspólne logowanie)

Revision ID: 0011_werkora
Revises: 0010_dokumenty
Create Date: 2026-12-11 22:00:00

Tylko dodaje kolumnę ``users.platform_user_id`` (unikalną, pustą dla kont z własnym hasłem).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0011_werkora"
down_revision: Union[str, Sequence[str], None] = "0010_dokumenty"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("platform_user_id", sa.BigInteger(), nullable=True, unique=True))


def downgrade() -> None:
    op.drop_column("users", "platform_user_id")
