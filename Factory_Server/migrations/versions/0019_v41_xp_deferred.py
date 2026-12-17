"""V4.1: XP above the daily cap is carried over instead of lost.

Revision ID: 0019
Revises: 0018
Additive: one new table.
"""
import sqlalchemy as sa
from alembic import op

revision = '0019'
down_revision = '0018'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'xp_deferred',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
        sa.Column('order_id', sa.Integer, sa.ForeignKey('orders.id', ondelete='CASCADE'), nullable=False),
        sa.Column('process_id', sa.Integer, sa.ForeignKey('processes.id'), nullable=False),
        sa.Column('amount', sa.Integer, nullable=False),
        sa.Column('released_amount', sa.Integer, nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('last_released_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index('ix_xp_deferred_user_id', 'xp_deferred', ['user_id'])


def downgrade():
    op.drop_table('xp_deferred')
