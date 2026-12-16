"""Wersjonowanie optymistyczne projektu i pamięć statusu sprzed „Wróć do wyceny”

Revision ID: a1f0c9d8e7b6
Revises: d1e2f3a4b5c6
Create Date: 2026-12-16 10:00:00

* projects.rev – licznik zmian projektu (sprawdzany przy zapisie: druga karta/osoba z nieaktualnym
  stanem dostaje 409 z prośbą o odświeżenie zamiast po cichu nadpisywać cudze zmiany);
* projects.reopened_from – status, z którego projekt wrócił do wyceny (panel nie obniża licznika
  „zaakceptowane”, gdy trwa budowa i powstaje nowa oferta).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a1f0c9d8e7b6"
down_revision: Union[str, Sequence[str], None] = "d1e2f3a4b5c6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("projects") as b:
        b.add_column(sa.Column("rev", sa.Integer(), nullable=False, server_default="1"))
        b.add_column(sa.Column("reopened_from", sa.String(20), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("projects") as b:
        b.drop_column("reopened_from")
        b.drop_column("rev")
