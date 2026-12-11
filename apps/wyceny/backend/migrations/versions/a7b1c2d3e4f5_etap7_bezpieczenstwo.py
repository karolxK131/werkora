"""Etap 7a – bezpieczeństwo i RODO: MFA, dziennik z IP, usuwanie firm i kont, anonimizacja klientów

Revision ID: a7b1c2d3e4f5
Revises: f9b6c7d8e0a1
Create Date: 2026-12-06 10:00:00

Tylko dodaje kolumny i jedną tabelę globalną (kody zapasowe MFA – dane konta, nie firmy, bez RLS jak
users/user_sessions). Funkcja wyzwalacza niezmienności dostaje kontrolowany wyjątek dla usuwania firmy i
retencji (E7-04c/e): przepuszcza zmianę tylko, gdy w transakcji ustawiono ``wyceny.purge = 'on'`` ORAZ
polecenie wykonuje właściciel tabeli (rola migracji / operatora). Rola aplikacji (wyceny_app) nadal nie może
zmienić ani usunąć danych niezmiennych, nawet ustawiając ``wyceny.purge``.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a7b1c2d3e4f5"
down_revision: Union[str, Sequence[str], None] = "f9b6c7d8e0a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TS = sa.DateTime(timezone=True)

FUNCTION_PURGE = r"""
CREATE OR REPLACE FUNCTION wyceny_immutable() RETURNS trigger AS $$
BEGIN
  -- warunki (np. tylko zatwierdzone wersje) są w klauzuli WHEN wyzwalacza; funkcja nie czyta kolumn,
  -- bo jest wspólna dla tabel o różnych kolumnach.
  -- Wyjątek (etap 7a): usuwanie firmy i retencja – tylko właściciel tabeli z wyceny.purge = 'on' w transakcji.
  IF current_setting('wyceny.purge', true) = 'on'
     AND (SELECT c.relowner FROM pg_class c WHERE c.oid = TG_RELID)
         = (SELECT r.oid FROM pg_roles r WHERE r.rolname = current_user) THEN
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
  END IF;
  RAISE EXCEPTION 'wyceny: % w tabeli % jest niedozwolone (dane niezmienne)', TG_OP, TG_TABLE_NAME
    USING ERRCODE = 'restrict_violation';
END $$ LANGUAGE plpgsql
"""


def upgrade() -> None:
    op.add_column("tenants", sa.Column("require_mfa", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("tenants", sa.Column("deletion_requested_at", TS, nullable=True))
    op.add_column("tenants", sa.Column("deletion_requested_by", sa.Integer(), nullable=True))
    op.add_column("users", sa.Column("totp_secret", sa.String(300), nullable=True))
    op.add_column("users", sa.Column("totp_pending_secret", sa.String(300), nullable=True))
    op.add_column("users", sa.Column("totp_enabled_at", TS, nullable=True))
    op.add_column("users", sa.Column("totp_last_step", sa.BigInteger(), nullable=True))
    op.add_column("users", sa.Column("deleted_at", TS, nullable=True))
    op.add_column("user_sessions", sa.Column("mfa_ok", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("audit_log", sa.Column("ip", sa.String(64), nullable=False, server_default=""))
    op.add_column("audit_log", sa.Column("user_agent", sa.String(200), nullable=False, server_default=""))
    op.add_column("clients", sa.Column("anonymized_at", TS, nullable=True))
    op.add_column("company_settings", sa.Column("offer_retention_years", sa.Integer(), nullable=False,
                                                server_default="6"))
    op.create_table(
        "user_recovery_codes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column("used_at", TS, nullable=True),
        sa.Column("created_at", TS, nullable=False),
    )
    op.create_index("ix_user_recovery_codes_user_id", "user_recovery_codes", ["user_id"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute(FUNCTION_PURGE)


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("CREATE OR REPLACE FUNCTION wyceny_immutable() RETURNS trigger AS $$ BEGIN "
                   "RAISE EXCEPTION 'wyceny: % w tabeli % jest niedozwolone (dane niezmienne)', TG_OP, TG_TABLE_NAME "
                   "USING ERRCODE = 'restrict_violation'; END $$ LANGUAGE plpgsql")
    op.drop_index("ix_user_recovery_codes_user_id", table_name="user_recovery_codes")
    op.drop_table("user_recovery_codes")
    for table, col in (("company_settings", "offer_retention_years"), ("clients", "anonymized_at"),
                       ("audit_log", "user_agent"), ("audit_log", "ip"), ("user_sessions", "mfa_ok"),
                       ("users", "deleted_at"), ("users", "totp_last_step"), ("users", "totp_enabled_at"),
                       ("users", "totp_pending_secret"), ("users", "totp_secret"),
                       ("tenants", "deletion_requested_by"), ("tenants", "deletion_requested_at"),
                       ("tenants", "require_mfa")):
        with op.batch_alter_table(table) as b:
            b.drop_column(col)
