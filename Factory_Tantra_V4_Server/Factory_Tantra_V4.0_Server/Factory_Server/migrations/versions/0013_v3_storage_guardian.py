"""v3.0: Storage Guardian tables + orders.archived_at/by (additive)

Revision ID: 0013
Revises: 0012
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('cleanup_runs',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('dry_run', sa.Boolean, nullable=False, server_default=sa.text('true')),
        sa.Column('triggered_by', sa.Integer, sa.ForeignKey('users.id'), nullable=True),
        sa.Column('report', postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column('warnings', postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column('bytes_freed', sa.BigInteger, nullable=False, server_default='0'))
    op.create_table('storage_snapshots',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('taken_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('total_bytes', sa.BigInteger, nullable=False),
        sa.Column('detail', postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")))
    op.create_index('ix_storage_snapshots_taken_at', 'storage_snapshots', ['taken_at'])
    op.add_column('orders', sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('orders', sa.Column('archived_by', sa.Integer, sa.ForeignKey('users.id'), nullable=True))


def downgrade():
    op.drop_column('orders', 'archived_by')
    op.drop_column('orders', 'archived_at')
    op.drop_table('storage_snapshots')
    op.drop_table('cleanup_runs')
