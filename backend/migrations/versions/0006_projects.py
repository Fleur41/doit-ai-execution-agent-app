"""projects that group tasks

Revision ID: 0006
Revises: 0005
"""
import sqlalchemy as sa
from alembic import op

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'projects',
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('name', sa.String(length=80), nullable=False),
        sa.Column('color', sa.String(length=8), nullable=False),
        sa.Column('deadline', sa.DateTime(timezone=True), nullable=True),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("color IN ('violet','blue','green','orange','pink','red')", name=op.f('ck_projects_color')),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_projects_user_id_users'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_projects')),
    )
    op.create_index('uq_projects_user_name', 'projects', ['user_id', sa.text('lower(name)')], unique=True)
    op.add_column('tasks', sa.Column('project_id', sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f('fk_tasks_project_id_projects'), 'tasks', 'projects', ['project_id'], ['id'], ondelete='SET NULL'
    )
    op.create_index('ix_tasks_project', 'tasks', ['project_id'])


def downgrade() -> None:
    op.drop_column('tasks', 'project_id')
    op.drop_table('projects')
