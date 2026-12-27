"""tasks that come back

Revision ID: 0008
Revises: 0007
"""
import sqlalchemy as sa
from alembic import op

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('tasks', sa.Column('repeat', sa.String(length=32), nullable=True))
    op.add_column('tasks', sa.Column('previous_id', sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f('fk_tasks_previous_id_tasks'), 'tasks', 'tasks', ['previous_id'], ['id'], ondelete='SET NULL'
    )
    op.create_unique_constraint(op.f('uq_tasks_previous_id'), 'tasks', ['previous_id'])


def downgrade() -> None:
    op.drop_constraint(op.f('uq_tasks_previous_id'), 'tasks', type_='unique')
    op.drop_constraint(op.f('fk_tasks_previous_id_tasks'), 'tasks', type_='foreignkey')
    op.drop_column('tasks', 'previous_id')
    op.drop_column('tasks', 'repeat')
