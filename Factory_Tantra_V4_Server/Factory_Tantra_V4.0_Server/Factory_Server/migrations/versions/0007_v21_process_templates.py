"""v2.1: reusable manufacturing process templates

Revision ID: 0007
Revises: 0006
"""
from alembic import op
import sqlalchemy as sa

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('process_templates',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(100), nullable=False, unique=True),
        sa.Column('description', sa.Text(), nullable=False, server_default=''),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.text('true')))
    op.create_table('process_template_steps',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('template_id', sa.Integer(), sa.ForeignKey('process_templates.id', ondelete='CASCADE'), nullable=False),
        sa.Column('process_id', sa.Integer(), sa.ForeignKey('processes.id'), nullable=False),
        sa.Column('sequence', sa.Integer(), nullable=False),
        sa.UniqueConstraint('template_id', 'process_id', name='uq_template_process'),
        sa.UniqueConstraint('template_id', 'sequence', name='uq_template_sequence'))
    op.create_index('ix_process_template_steps_template_id', 'process_template_steps', ['template_id'])


def downgrade():
    op.drop_table('process_template_steps')
    op.drop_table('process_templates')
