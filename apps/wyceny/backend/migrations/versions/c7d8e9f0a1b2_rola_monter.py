"""Rola „monter” w module Wyceny (decyzja D-W6)

Revision ID: c7d8e9f0a1b2
Revises: e5f6a7b8c9d0
Create Date: 2026-12-16 11:00:00

``tenant_members.role`` dopuszcza ``monter``: dostęp tylko do raportu z budowy (formularz i własne raporty),
bez ofert, kwot, klientów, cen i kosztów.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "c7d8e9f0a1b2"
down_revision: Union[str, Sequence[str], None] = "e5f6a7b8c9d0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_ROLES = "role IN ('owner', 'admin', 'estimator', 'employee', 'member')"
NEW_ROLES = "role IN ('owner', 'admin', 'estimator', 'employee', 'member', 'monter')"


def upgrade() -> None:
    with op.batch_alter_table("tenant_members") as b:
        b.drop_constraint("ck_tenant_members_role", type_="check")
        b.create_check_constraint("ck_tenant_members_role", NEW_ROLES)


def downgrade() -> None:
    # monter wraca do „pracownika” (też bez kosztów), by nie zostawić roli spoza ograniczenia
    op.execute("UPDATE tenant_members SET role = 'employee' WHERE role = 'monter'")
    with op.batch_alter_table("tenant_members") as b:
        b.drop_constraint("ck_tenant_members_role", type_="check")
        b.create_check_constraint("ck_tenant_members_role", OLD_ROLES)
