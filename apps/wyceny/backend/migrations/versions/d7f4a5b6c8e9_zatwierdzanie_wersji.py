"""Zatwierdzanie wersji i wyzwalacze niezmienności (etap 5b, E5-03)

Revision ID: d7f4a5b6c8e9
Revises: c6e3f4a5b7d8
Create Date: 2026-12-06 00:30:00

* project_versions: status (draft/approved), approved_at, approved_by;
* wersje, z których wystawiono oferty, zostają oznaczone jako zatwierdzone (oferta = wersja wysłana klientowi);
* wyzwalacze w bazie (SQLite i PostgreSQL): zatwierdzonej wersji i dokumentu nie da się zmienić ani usunąć
  nawet zapytaniem SQL z pominięciem aplikacji.

W PostgreSQL uzupełnienie statusu musi objąć wszystkie firmy: tabele mają FORCE ROW LEVEL SECURITY, więc
na czas tej jednej instrukcji migracja (rola właściciela) zdejmuje FORCE i od razu go przywraca.
Downgrade usuwa wyzwalacze i kolumny (statusy zatwierdzenia giną – wersje i oferty zostają).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "d7f4a5b6c8e9"
down_revision: Union[str, Sequence[str], None] = "c6e3f4a5b7d8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Kopia SQL z app/immutability.py z chwili tej migracji (migracja nie może zmieniać znaczenia razem z kodem).
PG_GUARDS = ["\nCREATE OR REPLACE FUNCTION wyceny_immutable() RETURNS trigger AS $$\nBEGIN\n  IF TG_TABLE_NAME = 'project_versions' AND TG_OP = 'UPDATE' AND OLD.status <> 'approved' THEN\n    RETURN NEW;\n  END IF;\n  RAISE EXCEPTION 'wyceny: % w tabeli % jest niedozwolone (dane niezmienne)', TG_OP, TG_TABLE_NAME\n    USING ERRCODE = 'restrict_violation';\nEND $$ LANGUAGE plpgsql\n", 'CREATE TRIGGER trg_documents_immutable BEFORE UPDATE OR DELETE ON documents FOR EACH ROW EXECUTE FUNCTION wyceny_immutable()', "CREATE TRIGGER trg_versions_immutable BEFORE UPDATE OR DELETE ON project_versions FOR EACH ROW WHEN (OLD.status = 'approved') EXECUTE FUNCTION wyceny_immutable()"]
PG_DROP = ['DROP TRIGGER IF EXISTS trg_versions_immutable ON project_versions', 'DROP TRIGGER IF EXISTS trg_documents_immutable ON documents', 'DROP FUNCTION IF EXISTS wyceny_immutable()']
SQLITE_GUARDS = ["CREATE TRIGGER trg_documents_no_update BEFORE UPDATE ON documents BEGIN SELECT RAISE(ABORT, 'wyceny: UPDATE w tabeli documents jest niedozwolone (dane niezmienne)'); END", "CREATE TRIGGER trg_documents_no_delete BEFORE DELETE ON documents BEGIN SELECT RAISE(ABORT, 'wyceny: DELETE w tabeli documents jest niedozwolone (dane niezmienne)'); END", "CREATE TRIGGER trg_versions_no_update BEFORE UPDATE ON project_versions WHEN OLD.status = 'approved' BEGIN SELECT RAISE(ABORT, 'wyceny: zmiana zatwierdzonej wersji jest niedozwolona'); END", "CREATE TRIGGER trg_versions_no_delete BEFORE DELETE ON project_versions WHEN OLD.status = 'approved' BEGIN SELECT RAISE(ABORT, 'wyceny: usunięcie zatwierdzonej wersji jest niedozwolone'); END"]
SQLITE_DROP = ['DROP TRIGGER IF EXISTS trg_versions_no_delete', 'DROP TRIGGER IF EXISTS trg_versions_no_update', 'DROP TRIGGER IF EXISTS trg_documents_no_delete', 'DROP TRIGGER IF EXISTS trg_documents_no_update']

BACKFILL = ("UPDATE project_versions SET status = 'approved', approved_at = created_at "
            "WHERE id IN (SELECT version_id FROM offers)")


def upgrade() -> None:
    pg = op.get_bind().dialect.name == "postgresql"
    with op.batch_alter_table("project_versions") as b:
        b.add_column(sa.Column("status", sa.String(10), nullable=False, server_default="draft"))
        b.add_column(sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
        b.add_column(sa.Column("approved_by", sa.Integer(), nullable=True))
        b.create_foreign_key("fk_project_versions_approved_by", "users", ["approved_by"], ["id"])
    if pg:
        op.create_check_constraint("ck_project_versions_status", "project_versions", "status IN ('draft', 'approved')")
        for t in ("project_versions", "offers"):
            op.execute(f"ALTER TABLE {t} NO FORCE ROW LEVEL SECURITY")
        op.execute(BACKFILL)
        for t in ("project_versions", "offers"):
            op.execute(f"ALTER TABLE {t} FORCE ROW LEVEL SECURITY")
        for sql in PG_GUARDS:
            op.execute(sql)
    else:
        op.execute(BACKFILL)
        for sql in SQLITE_GUARDS:
            op.execute(sql)


def downgrade() -> None:
    pg = op.get_bind().dialect.name == "postgresql"
    for sql in (PG_DROP if pg else SQLITE_DROP):
        op.execute(sql)
    if pg:
        op.drop_constraint("ck_project_versions_status", "project_versions", type_="check")
    with op.batch_alter_table("project_versions") as b:
        b.drop_constraint("fk_project_versions_approved_by", type_="foreignkey")
        b.drop_column("approved_by")
        b.drop_column("approved_at")
        b.drop_column("status")
