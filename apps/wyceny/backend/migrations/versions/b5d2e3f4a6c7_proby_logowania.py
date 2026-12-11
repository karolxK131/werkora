"""Nieudane próby logowania – limit prób (etap 4a, E4-03a)

Revision ID: b5d2e3f4a6c7
Revises: a4c1d2e3f4b5
Create Date: 2026-12-05 22:10:00

Tabela globalna login_attempts (skróty HMAC konta i adresu IP, bez jawnych danych). Tylko dodaje tabelę.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b5d2e3f4a6c7"
down_revision: Union[str, Sequence[str], None] = "a4c1d2e3f4b5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "login_attempts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("account_key", sa.String(64), nullable=False),
        sa.Column("ip_key", sa.String(64), nullable=False),
    )
    op.create_index("ix_login_attempts_ts", "login_attempts", ["ts"])
    op.create_index("ix_login_attempts_account_key", "login_attempts", ["account_key"])
    op.create_index("ix_login_attempts_ip_key", "login_attempts", ["ip_key"])


def downgrade() -> None:
    op.drop_index("ix_login_attempts_ip_key", table_name="login_attempts")
    op.drop_index("ix_login_attempts_account_key", table_name="login_attempts")
    op.drop_index("ix_login_attempts_ts", table_name="login_attempts")
    op.drop_table("login_attempts")
