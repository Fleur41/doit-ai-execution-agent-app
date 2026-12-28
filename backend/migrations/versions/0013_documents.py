"""the text of a document that a conversation is about

Revision ID: 0013
Revises: 0012
"""
import sqlalchemy as sa
from alembic import op

revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('conversations', sa.Column('document_name', sa.String(length=200), nullable=True))
    op.add_column('conversations', sa.Column('document', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('conversations', 'document')
    op.drop_column('conversations', 'document_name')
