"""Sesje logowania po stronie serwera (etap 4a, E4-01, ADR-005)

Revision ID: a4c1d2e3f4b5
Revises: f3b4c5d6e7a8
Create Date: 2026-12-05 21:40:00

Nowa tabela globalna user_sessions (bez RLS – sesja należy do konta; aktywna firma jest sprawdzana
z członkostwem przy każdym żądaniu). Tylko dodaje tabelę – dane bez zmian. Po aktualizacji
dotychczasowe tokeny JWT przestają działać: wszyscy logują się ponownie.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a4c1d2e3f4b5"
down_revision: Union[str, Sequence[str], None] = "f3b4c5d6e7a8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "user_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("csrf_token", sa.String(64), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id", ondelete="SET NULL"), nullable=True),
        sa.Column("token_version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_agent", sa.String(200), nullable=False),
        sa.UniqueConstraint("token_hash", name="uq_user_sessions_token_hash"),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])
    op.create_index("ix_user_sessions_expires_at", "user_sessions", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_user_sessions_expires_at", table_name="user_sessions")
    op.drop_index("ix_user_sessions_user_id", table_name="user_sessions")
    op.drop_table("user_sessions")
