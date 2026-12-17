"""v3.0: order-level financial records (actual vs estimated cost entries, customer price) - additive

Revision ID: 0014
Revises: 0013
"""
from alembic import op
import sqlalchemy as sa

revision = '0014'
down_revision = '0013'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('order_financials',
        sa.Column('order_id', sa.Integer, sa.ForeignKey('orders.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('customer_price', sa.Numeric(14, 2), nullable=True),
        sa.Column('price_note', sa.String(200), nullable=False, server_default=''),
        sa.Column('updated_by', sa.Integer, sa.ForeignKey('users.id'), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_table('order_costs',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('order_id', sa.Integer, sa.ForeignKey('orders.id', ondelete='CASCADE'), nullable=False),
        sa.Column('kind', sa.String(20), nullable=False),            # material/labour/machine/electricity/outsourced/rework/other
        sa.Column('basis', sa.String(10), nullable=False),           # actual | estimate
        sa.Column('amount', sa.Numeric(14, 2), nullable=False),
        sa.Column('incurred_on', sa.Date, nullable=False, server_default=sa.func.current_date()),
        sa.Column('note', sa.String(300), nullable=False, server_default=''),
        sa.Column('created_by', sa.Integer, sa.ForeignKey('users.id'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('voided_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('voided_by', sa.Integer, sa.ForeignKey('users.id'), nullable=True),
        sa.Column('void_reason', sa.String(300), nullable=False, server_default=''),
        sa.CheckConstraint("amount >= 0", name="ck_order_cost_nonneg"),
        sa.CheckConstraint("basis in ('actual','estimate')", name="ck_order_cost_basis"))
    op.create_index('ix_order_costs_order_id', 'order_costs', ['order_id'])


def downgrade():
    op.drop_table('order_costs')
    op.drop_table('order_financials')
