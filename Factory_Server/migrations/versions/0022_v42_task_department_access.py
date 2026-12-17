"""V4.2: per-task department access ("open this one task to another department").

Revision ID: 0022
Revises: 0021
Additive only: one new table. Removing access marks the row removed (history is kept); nothing else is touched.
"""
import sqlalchemy as sa
from alembic import op

revision = '0022'
down_revision = '0021'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'task_department_access',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('component_process_id', sa.Integer(), sa.ForeignKey('component_processes.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('department_id', sa.Integer(), sa.ForeignKey('departments.id'), nullable=False, index=True),
        sa.Column('reason', sa.Text(), nullable=False, server_default=''),
        sa.Column('added_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('added_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('removed_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('removed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('removed_reason', sa.Text(), nullable=False, server_default=''),
    )
    op.create_index('uq_task_dept_access_active', 'task_department_access', ['component_process_id', 'department_id'],
                    unique=True, postgresql_where=sa.text('removed_at IS NULL'))


def downgrade():
    op.drop_index('uq_task_dept_access_active', table_name='task_department_access')
    op.drop_table('task_department_access')
