"""v2.3: skill profiles, assessments, training, task contributions, assignment overrides (additive)

Revision ID: 0010
Revises: 0009
"""
from alembic import op
import sqlalchemy as sa

revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('process_skill_requirements',
        sa.Column('process_id', sa.Integer, sa.ForeignKey('processes.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('min_rating', sa.Integer, nullable=False, server_default='0'),
        sa.Column('restricted', sa.Boolean, nullable=False, server_default=sa.text('false')),
        sa.Column('updated_by', sa.Integer, sa.ForeignKey('users.id'), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('min_rating between 0 and 100', name='ck_psr_range'))
    op.create_table('skill_profiles',
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('process_id', sa.Integer, sa.ForeignKey('processes.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('rating', sa.Float, nullable=False, server_default='0'),
        sa.Column('quality_ema', sa.Float, nullable=True),
        sa.Column('samples', sa.Integer, nullable=False, server_default='0'),
        sa.Column('last_assessed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_activity_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('rating between 0 and 100', name='ck_skill_rating_range'))
    op.create_table('skill_assessments',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
        sa.Column('process_id', sa.Integer, sa.ForeignKey('processes.id'), nullable=False),
        sa.Column('assessor_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
        sa.Column('score', sa.Integer, nullable=False),
        sa.Column('kind', sa.String(20), nullable=False),
        sa.Column('rating_before', sa.Float, nullable=False, server_default='0'),
        sa.Column('rating_after', sa.Float, nullable=False, server_default='0'),
        sa.Column('note', sa.Text, nullable=False, server_default=''),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('score between 0 and 100', name='ck_assess_score'))
    op.create_index('ix_skill_assessments_user_id', 'skill_assessments', ['user_id'])
    op.execute("CREATE TRIGGER trg_skill_assessments_immutable BEFORE UPDATE OR DELETE ON skill_assessments "
               "FOR EACH ROW EXECUTE FUNCTION forbid_mutation();")
    op.create_table('training_records',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
        sa.Column('process_id', sa.Integer, sa.ForeignKey('processes.id'), nullable=True),
        sa.Column('title', sa.String(200), nullable=False),
        sa.Column('trainer_id', sa.Integer, sa.ForeignKey('users.id'), nullable=True),
        sa.Column('status', sa.String(12), nullable=False, server_default='planned'),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('note', sa.Text, nullable=False, server_default=''),
        sa.Column('created_by', sa.Integer, sa.ForeignKey('users.id'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index('ix_training_records_user_id', 'training_records', ['user_id'])
    op.create_table('task_contributions',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('component_process_id', sa.Integer, sa.ForeignKey('component_processes.id'), nullable=False),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
        sa.Column('share_pct', sa.Integer, nullable=False),
        sa.Column('role', sa.String(60), nullable=False, server_default=''),
        sa.Column('status', sa.String(12), nullable=False, server_default='active'),
        sa.Column('created_by', sa.Integer, sa.ForeignKey('users.id'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('share_pct between 1 and 100', name='ck_contrib_share'))
    op.create_index('ix_task_contributions_component_process_id', 'task_contributions', ['component_process_id'])
    op.create_index('uq_contrib_active', 'task_contributions', ['component_process_id', 'user_id'], unique=True,
                    postgresql_where=sa.text("status = 'active'"))
    op.create_table('assignment_overrides',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('component_process_id', sa.Integer, sa.ForeignKey('component_processes.id'), nullable=False),
        sa.Column('assignee_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
        sa.Column('manager_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
        sa.Column('assignee_rating', sa.Float, nullable=False, server_default='0'),
        sa.Column('required_rating', sa.Integer, nullable=False, server_default='0'),
        sa.Column('restricted', sa.Boolean, nullable=False, server_default=sa.text('false')),
        sa.Column('reason', sa.Text, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index('ix_assignment_overrides_component_process_id', 'assignment_overrides', ['component_process_id'])


def downgrade():
    # Reversible but drops the v2.3 skill tables and their history: back up first.
    op.drop_table('assignment_overrides')
    op.drop_table('task_contributions')
    op.drop_table('training_records')
    op.execute("DROP TRIGGER IF EXISTS trg_skill_assessments_immutable ON skill_assessments")
    op.drop_table('skill_assessments')
    op.drop_table('skill_profiles')
    op.drop_table('process_skill_requirements')
