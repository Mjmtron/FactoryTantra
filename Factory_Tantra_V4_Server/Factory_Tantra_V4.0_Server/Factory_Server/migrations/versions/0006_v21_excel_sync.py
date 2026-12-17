"""v2.1: permanent component identification, Excel import sessions, component revision history

Additive only. Existing components get empty part_number/revision and lifecycle 'active'.

Revision ID: 0006
Revises: 0005
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('components', sa.Column('part_number', sa.String(100), nullable=False, server_default=''))
    op.add_column('components', sa.Column('description', sa.Text(), nullable=False, server_default=''))
    op.add_column('components', sa.Column('drawing_revision', sa.String(30), nullable=False, server_default=''))
    op.add_column('components', sa.Column('sheet_length_mm', sa.Numeric(10, 2), nullable=True))
    op.add_column('components', sa.Column('sheet_width_mm', sa.Numeric(10, 2), nullable=True))
    op.add_column('components', sa.Column('lifecycle', sa.String(12), nullable=False, server_default='active'))
    op.add_column('components', sa.Column('lifecycle_reason', sa.Text(), nullable=False, server_default=''))
    op.create_check_constraint('ck_component_lifecycle', 'components', "lifecycle in ('active','review','cancelled')")
    op.create_index('uq_component_part_in_suborder', 'components', ['suborder_id', 'part_number'], unique=True,
                    postgresql_where=sa.text("part_number <> ''"))
    op.create_table('excel_import_sessions',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('filename', sa.String(255), nullable=False),
        sa.Column('sha256', sa.String(64), nullable=False),
        sa.Column('stored_path', sa.Text(), nullable=False, server_default=''),
        sa.Column('status', sa.String(20), nullable=False, server_default='previewed'),
        sa.Column('order_number', sa.String(60), nullable=False, server_default=''),
        sa.Column('order_id', sa.Integer(), sa.ForeignKey('orders.id'), nullable=True),
        sa.Column('revision_no', sa.Integer(), nullable=True),
        sa.Column('mapping', JSONB(), nullable=False, server_default='{}'),
        sa.Column('options', JSONB(), nullable=False, server_default='{}'),
        sa.Column('rows', JSONB(), nullable=False, server_default='[]'),
        sa.Column('summary', JSONB(), nullable=False, server_default='{}'),
        sa.Column('uploaded_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('decided_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('decision_note', sa.Text(), nullable=False, server_default=''))
    for c in ('sha256', 'status', 'order_number', 'order_id'):
        op.create_index(f'ix_excel_import_sessions_{c}', 'excel_import_sessions', [c])
    op.create_table('excel_import_changes',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('session_id', sa.Integer(), sa.ForeignKey('excel_import_sessions.id', ondelete='CASCADE'), nullable=False),
        sa.Column('row_no', sa.Integer(), nullable=True),
        sa.Column('category', sa.String(20), nullable=False),
        sa.Column('component_id', sa.Integer(), sa.ForeignKey('components.id', ondelete='SET NULL'), nullable=True),
        sa.Column('part_number', sa.String(100), nullable=False, server_default=''),
        sa.Column('name', sa.String(200), nullable=False, server_default=''),
        sa.Column('data', JSONB(), nullable=False, server_default='{}'),
        sa.Column('diffs', JSONB(), nullable=False, server_default='{}'),
        sa.Column('warnings', JSONB(), nullable=False, server_default='[]'),
        sa.Column('errors', JSONB(), nullable=False, server_default='[]'),
        sa.Column('needs_decision', sa.Boolean(), nullable=False, server_default=sa.text('false')),
        sa.Column('options', JSONB(), nullable=False, server_default='[]'),
        sa.Column('resolution', sa.String(20), nullable=False, server_default='pending'),
        sa.Column('resolution_reason', sa.Text(), nullable=False, server_default=''),
        sa.Column('target_suborder_id', sa.Integer(), nullable=True),
        sa.Column('link_component_id', sa.Integer(), nullable=True))
    op.create_index('ix_excel_import_changes_session_id', 'excel_import_changes', ['session_id'])
    op.create_table('component_revisions',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('component_id', sa.Integer(), sa.ForeignKey('components.id', ondelete='CASCADE'), nullable=False),
        sa.Column('revision_no', sa.Integer(), nullable=False),
        sa.Column('source', sa.String(20), nullable=False),
        sa.Column('session_id', sa.Integer(), sa.ForeignKey('excel_import_sessions.id', ondelete='SET NULL'), nullable=True),
        sa.Column('changed_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('snapshot', JSONB(), nullable=False, server_default='{}'),
        sa.Column('changes', JSONB(), nullable=False, server_default='{}'),
        sa.Column('note', sa.Text(), nullable=False, server_default=''),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('component_id', 'revision_no', name='uq_component_revision'))
    op.create_index('ix_component_revisions_component_id', 'component_revisions', ['component_id'])


def downgrade():
    op.drop_table('component_revisions')
    op.drop_table('excel_import_changes')
    op.drop_table('excel_import_sessions')
    op.drop_index('uq_component_part_in_suborder', 'components')
    op.drop_constraint('ck_component_lifecycle', 'components')
    for c in ('lifecycle_reason', 'lifecycle', 'sheet_width_mm', 'sheet_length_mm', 'drawing_revision', 'description', 'part_number'):
        op.drop_column('components', c)
