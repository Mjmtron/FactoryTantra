"""V4.1: shared department work - task participants.

Revision ID: 0018
Revises: 0017
Additive only: one new table. Existing assignees and everyone who already logged production on a step are copied in as
participants so no history is lost. component_processes.assigned_user_id is kept (it now means "lead / first to take it").
"""
import sqlalchemy as sa
from alembic import op

revision = '0018'
down_revision = '0017'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'task_participants',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('component_process_id', sa.Integer, sa.ForeignKey('component_processes.id'), nullable=False),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
        sa.Column('joined_via', sa.String(24), nullable=False, server_default='self_join'),
        sa.Column('shared_by_user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=True),
        sa.Column('joined_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('component_process_id', 'user_id', name='uq_task_participant'),
    )
    op.create_index('ix_task_participants_component_process_id', 'task_participants', ['component_process_id'])
    op.create_index('ix_task_participants_user_id', 'task_participants', ['user_id'])
    op.execute("INSERT INTO task_participants (component_process_id, user_id, joined_via) "
               "SELECT id, assigned_user_id, 'backfill_assigned' FROM component_processes WHERE assigned_user_id IS NOT NULL")
    op.execute("INSERT INTO task_participants (component_process_id, user_id, joined_via) "
               "SELECT DISTINCT component_process_id, user_id, 'backfill_logs' FROM production_logs "
               "ON CONFLICT ON CONSTRAINT uq_task_participant DO NOTHING")


def downgrade():
    op.drop_table('task_participants')
