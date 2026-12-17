"""V4.2: stock valuation - a unit price per inventory item (owner/finance only). Additive; nullable (no price = unpriced).

Revision ID: 0023
Revises: 0022
"""
import sqlalchemy as sa
from alembic import op

revision = '0023'
down_revision = '0022'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('inventory_items', sa.Column('unit_price', sa.Numeric(14, 4), nullable=True))
    op.add_column('inventory_items', sa.Column('unit_price_updated_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('inventory_items', sa.Column('unit_price_updated_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True))
    op.create_check_constraint('ck_inv_price_nonneg', 'inventory_items', 'unit_price IS NULL OR unit_price >= 0')


def downgrade():
    op.drop_constraint('ck_inv_price_nonneg', 'inventory_items', type_='check')
    op.drop_column('inventory_items', 'unit_price_updated_by')
    op.drop_column('inventory_items', 'unit_price_updated_at')
    op.drop_column('inventory_items', 'unit_price')
