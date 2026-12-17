"""V4.3: order_claims - reserve a stage of an upcoming whole order. New table only; nothing existing is touched.

Revision ID: 0025
Revises: 0024
"""
import sqlalchemy as sa
from alembic import op

revision = '0025'
down_revision = '0024'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'order_claims',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('order_id', sa.Integer(), sa.ForeignKey('orders.id', ondelete='CASCADE'), nullable=False),
        sa.Column('process_id', sa.Integer(), sa.ForeignKey('processes.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('status', sa.String(12), nullable=False, server_default='active'),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('released_at', sa.DateTime(), nullable=True),
        sa.Column('released_by', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
    )
    op.create_index('ix_order_claims_order_id', 'order_claims', ['order_id'])
    op.create_index('ix_order_claims_user_id', 'order_claims', ['user_id'])
    op.create_index('uq_order_claim_active', 'order_claims', ['order_id', 'process_id', 'user_id'], unique=True,
                    postgresql_where=sa.text("status = 'active'"))


def downgrade():
    op.drop_table('order_claims')
