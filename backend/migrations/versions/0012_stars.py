"""stars, and the days on which a repeating task was finished

Revision ID: 0012
Revises: 0011
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('tasks', sa.Column('starred', sa.Boolean(), nullable=False, server_default='false'))
    op.add_column(
        'tasks', sa.Column('done_days', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='[]')
    )


def downgrade() -> None:
    op.drop_column('tasks', 'done_days')
    op.drop_column('tasks', 'starred')
