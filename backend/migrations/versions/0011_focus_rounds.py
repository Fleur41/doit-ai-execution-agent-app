"""focus rounds that go on by themselves, and time spent on breaks

Revision ID: 0011
Revises: 0010
"""
import sqlalchemy as sa
from alembic import op

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('user_preferences', sa.Column('long_break_minutes', sa.Integer(), nullable=False, server_default='15'))
    op.add_column('user_preferences', sa.Column('auto_rounds', sa.Boolean(), nullable=False, server_default='false'))
    op.create_check_constraint(
        op.f('ck_user_preferences_long_break_minutes'), 'user_preferences', 'long_break_minutes BETWEEN 0 AND 60'
    )
    op.add_column('focus_sessions', sa.Column('break_seconds', sa.Integer(), nullable=False, server_default='0'))
    op.add_column('productivity_metrics', sa.Column('break_seconds', sa.Integer(), nullable=False, server_default='0'))


def downgrade() -> None:
    op.drop_column('productivity_metrics', 'break_seconds')
    op.drop_column('focus_sessions', 'break_seconds')
    op.drop_constraint(op.f('ck_user_preferences_long_break_minutes'), 'user_preferences', type_='check')
    op.drop_column('user_preferences', 'auto_rounds')
    op.drop_column('user_preferences', 'long_break_minutes')
