"""V4.2: Excel "pdf name" per part, and order <-> drawing folder links (an order may use several folders, a folder several orders).

Revision ID: 0021
Revises: 0020
Additive only: one column with an empty default, one link table (back-filled from drawing_folders.order_id). Nothing is deleted.
"""
import sqlalchemy as sa
from alembic import op

revision = '0021'
down_revision = '0020'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('components', sa.Column('pdf_name', sa.String(300), nullable=False, server_default=''))
    op.create_table(
        'order_drawing_folders',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('order_id', sa.Integer(), sa.ForeignKey('orders.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('folder_id', sa.Integer(), sa.ForeignKey('drawing_folders.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('subpath', sa.String(1000), nullable=False, server_default=''),
        sa.Column('linked_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('linked_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('order_id', 'folder_id', 'subpath', name='uq_order_drawing_folder'),
    )
    op.execute("INSERT INTO order_drawing_folders (order_id, folder_id) "
               "SELECT order_id, id FROM drawing_folders WHERE order_id IS NOT NULL")


def downgrade():
    op.drop_table('order_drawing_folders')
    op.drop_column('components', 'pdf_name')
