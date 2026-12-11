"""kanban: kolejność zadań w kolumnach

Revision ID: 0009_kanban
Revises: 0008_zadania
Create Date: 2026-12-07 13:10:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0009_kanban'
down_revision: Union[str, Sequence[str], None] = '0008_zadania'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('tasks', sa.Column('position', sa.Integer(), server_default='0', nullable=False))
    # istniejące zadania: kolejność jak na liście (termin, potem id)
    op.execute("""
        UPDATE tasks t SET position = s.rn FROM (
            SELECT id, row_number() OVER (PARTITION BY project_id, status
                                          ORDER BY due_date NULLS LAST, id) - 1 AS rn
            FROM tasks) s
        WHERE s.id = t.id
    """)
    op.create_index('ix_tasks_board', 'tasks', ['project_id', 'status', 'position'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_tasks_board', table_name='tasks')
    op.drop_column('tasks', 'position')
