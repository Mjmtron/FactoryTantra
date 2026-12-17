"""v2.1: material specifications (family/grade/thickness range), thickness list, sheet sizes, ledger traceability

Additive only: no existing row is changed or removed. The immutable-ledger triggers are untouched (they only forbid
UPDATE/DELETE of rows; adding nullable columns is allowed).

Revision ID: 0005
Revises: 0004
"""
from alembic import op
import sqlalchemy as sa

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('materials', sa.Column('family', sa.String(50), nullable=False, server_default=''))
    op.add_column('materials', sa.Column('min_thickness_mm', sa.Numeric(6, 2), nullable=True))
    op.add_column('materials', sa.Column('max_thickness_mm', sa.Numeric(6, 2), nullable=True))
    op.create_check_constraint('ck_material_thickness_range', 'materials',
        "min_thickness_mm is null or max_thickness_mm is null or (min_thickness_mm > 0 and min_thickness_mm <= max_thickness_mm)")
    op.create_table('material_thicknesses',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('material_id', sa.Integer(), sa.ForeignKey('materials.id', ondelete='CASCADE'), nullable=False),
        sa.Column('thickness_mm', sa.Numeric(6, 2), nullable=False),
        sa.UniqueConstraint('material_id', 'thickness_mm', name='uq_material_thickness'))
    op.create_index('ix_material_thicknesses_material_id', 'material_thicknesses', ['material_id'])
    op.create_table('sheet_sizes',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(60), nullable=False, unique=True),
        sa.Column('length_mm', sa.Numeric(10, 2), nullable=False),
        sa.Column('width_mm', sa.Numeric(10, 2), nullable=False),
        sa.Column('is_standard', sa.Boolean(), nullable=False, server_default=sa.text('false')),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.text('true')),
        sa.UniqueConstraint('length_mm', 'width_mm', name='uq_sheet_size_dims'),
        sa.CheckConstraint('length_mm > 0 and width_mm > 0', name='ck_sheet_size_pos'))
    for col, ref in (('department_id', 'departments'), ('employee_id', 'users'), ('order_id', 'orders'), ('component_id', 'components')):
        op.add_column('inventory_transactions', sa.Column(col, sa.Integer(), sa.ForeignKey(f'{ref}.id'), nullable=True))
        op.create_index(f'ix_inventory_transactions_{col}', 'inventory_transactions', [col])
    op.add_column('inventory_transactions', sa.Column('purpose', sa.Text(), nullable=False, server_default=''))
    op.add_column('inventory_transactions', sa.Column('supplier', sa.String(150), nullable=False, server_default=''))
    op.add_column('inventory_transactions', sa.Column('purchase_reference', sa.String(100), nullable=False, server_default=''))


def downgrade():
    for c in ('purchase_reference', 'supplier', 'purpose'):
        op.drop_column('inventory_transactions', c)
    for c in ('component_id', 'order_id', 'employee_id', 'department_id'):
        op.drop_index(f'ix_inventory_transactions_{c}', 'inventory_transactions')
        op.drop_column('inventory_transactions', c)
    op.drop_table('sheet_sizes')
    op.drop_table('material_thicknesses')
    op.drop_constraint('ck_material_thickness_range', 'materials')
    for c in ('max_thickness_mm', 'min_thickness_mm', 'family'):
        op.drop_column('materials', c)
