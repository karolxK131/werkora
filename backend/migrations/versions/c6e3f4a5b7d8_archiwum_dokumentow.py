"""Archiwum dokumentów i ofert (etap 5a, E5-01/E5-02)

Revision ID: c6e3f4a5b7d8
Revises: b5d2e3f4a6c7
Create Date: 2026-12-05 22:40:00

* tabela documents (dane firmy: tenant_id, w PostgreSQL RLS + FORCE jak pozostałe tabele firm),
* offers: document_id, breakdown_document_id, options, reconstructed.

Tylko dodaje – istniejące oferty dostają document_id = NULL (PDF odtwarzany przy pierwszym pobraniu
i oznaczany jako odtworzony, decyzja H-4). Downgrade usuwa kolumny i tabelę (pliki w magazynie zostają).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c6e3f4a5b7d8"
down_revision: Union[str, Sequence[str], None] = "b5d2e3f4a6c7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CURRENT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def _json():
    return sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    pg = op.get_bind().dialect.name == "postgresql"
    op.create_table(
        "documents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("storage_key", sa.String(300), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("mime", sa.String(100), nullable=False),
        sa.Column("filename", sa.String(200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("meta", _json(), nullable=False),
        sa.UniqueConstraint("storage_key", name="uq_documents_storage_key"),
        sa.CheckConstraint("size >= 0", name="ck_documents_size"),
    )
    op.create_index("ix_documents_tenant_id", "documents", ["tenant_id"])
    with op.batch_alter_table("offers") as b:
        b.add_column(sa.Column("document_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("breakdown_document_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("options", _json(), nullable=True))
        b.add_column(sa.Column("reconstructed", sa.Boolean(), nullable=False, server_default=sa.false()))
        b.create_foreign_key("fk_offers_document_id", "documents", ["document_id"], ["id"])
        b.create_foreign_key("fk_offers_breakdown_document_id", "documents", ["breakdown_document_id"], ["id"])
    if pg:
        op.execute("ALTER TABLE documents ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE documents FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant_isolation ON documents USING (tenant_id = {CURRENT}) "
                   f"WITH CHECK (tenant_id = {CURRENT})")


def downgrade() -> None:
    with op.batch_alter_table("offers") as b:
        b.drop_constraint("fk_offers_breakdown_document_id", type_="foreignkey")
        b.drop_constraint("fk_offers_document_id", type_="foreignkey")
        b.drop_column("reconstructed")
        b.drop_column("options")
        b.drop_column("breakdown_document_id")
        b.drop_column("document_id")
    op.drop_index("ix_documents_tenant_id", table_name="documents")
    op.drop_table("documents")  # polityka RLS znika razem z tabelą
