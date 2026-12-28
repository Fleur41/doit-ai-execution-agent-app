"""reminders at an exact time, snoozed or removed

Revision ID: 0010
Revises: 0009
"""
import sqlalchemy as sa
from alembic import op

revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('tasks', sa.Column('remind_at', sa.DateTime(timezone=True), nullable=True))
    op.create_index(
        'ix_tasks_remind_at', 'tasks', ['remind_at'], unique=False, postgresql_where=sa.text('remind_at IS NOT NULL')
    )
    op.add_column('reminders', sa.Column('snoozed_until', sa.DateTime(timezone=True), nullable=True))
    op.add_column('reminders', sa.Column('dismissed_at', sa.DateTime(timezone=True), nullable=True))
    op.create_index(
        'ix_reminders_snoozed_until', 'reminders', ['snoozed_until'], unique=False,
        postgresql_where=sa.text('snoozed_until IS NOT NULL'),
    )


def downgrade() -> None:
    op.drop_index('ix_reminders_snoozed_until', table_name='reminders')
    op.drop_column('reminders', 'dismissed_at')
    op.drop_column('reminders', 'snoozed_until')
    op.drop_index('ix_tasks_remind_at', table_name='tasks')
    op.drop_column('tasks', 'remind_at')
