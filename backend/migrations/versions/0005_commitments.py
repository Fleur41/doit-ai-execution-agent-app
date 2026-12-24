"""what other people promised the user

Revision ID: 0005
Revises: 0004
"""
import sqlalchemy as sa
from alembic import op

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'commitments',
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('person', sa.String(length=100), nullable=False),
        sa.Column('what', sa.String(length=200), nullable=False),
        sa.Column('quote', sa.Text(), nullable=False),
        sa.Column('meeting', sa.String(length=200), nullable=False),
        sa.Column('due_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('done_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_commitments_user_id_users'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_commitments')),
    )
    op.create_index('ix_commitments_user_done', 'commitments', ['user_id', 'done_at'])


def downgrade() -> None:
    op.drop_table('commitments')
