"""v3.0: Drawing Vault (indexed PDF drawings, component links) - additive only

Revision ID: 0011
Revises: 0010
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('drawing_folders',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('path', sa.String(1000), nullable=False, unique=True),
        sa.Column('is_active', sa.Boolean, nullable=False, server_default=sa.text('true')),
        sa.Column('created_by', sa.Integer, sa.ForeignKey('users.id'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('last_scan_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_scan_error', sa.Text, nullable=False, server_default=''))
    op.create_table('drawing_files',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('folder_id', sa.Integer, sa.ForeignKey('drawing_folders.id'), nullable=False),
        sa.Column('rel_path', sa.String(1000), nullable=False),
        sa.Column('filename', sa.String(300), nullable=False),
        sa.Column('sha256', sa.String(64), nullable=False),
        sa.Column('size_bytes', sa.BigInteger, nullable=False),
        sa.Column('mtime_ns', sa.BigInteger, nullable=False),
        sa.Column('page_count', sa.Integer, nullable=False, server_default='0'),
        sa.Column('status', sa.String(12), nullable=False, server_default='active'),
        sa.Column('text_excerpt', sa.Text, nullable=False, server_default=''),
        sa.Column('has_text', sa.Boolean, nullable=False, server_default=sa.text('false')),
        sa.Column('drawing_number', sa.String(100), nullable=False, server_default=''),
        sa.Column('revision', sa.String(30), nullable=False, server_default=''),
        sa.Column('meta', postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column('meta_confidence', sa.Float, nullable=False, server_default='0'),
        sa.Column('meta_confirmed', sa.Boolean, nullable=False, server_default=sa.text('false')),
        sa.Column('confirmed_by', sa.Integer, sa.ForeignKey('users.id'), nullable=True),
        sa.Column('duplicate_of_id', sa.Integer, sa.ForeignKey('drawing_files.id'), nullable=True),
        sa.Column('first_seen_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('last_seen_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('missing_since', sa.DateTime(timezone=True), nullable=True),
        sa.Column('replaced_by_id', sa.Integer, sa.ForeignKey('drawing_files.id'), nullable=True))
    op.create_index('ix_drawing_files_folder_id', 'drawing_files', ['folder_id'])
    op.create_index('ix_drawing_files_filename', 'drawing_files', ['filename'])
    op.create_index('ix_drawing_files_sha256', 'drawing_files', ['sha256'])
    op.create_index('ix_drawing_files_status', 'drawing_files', ['status'])
    op.create_index('ix_drawing_files_drawing_number', 'drawing_files', ['drawing_number'])
    op.create_index('uq_drawing_active_path', 'drawing_files', ['folder_id', 'rel_path'], unique=True,
                    postgresql_where=sa.text("status in ('active','missing')"))
    op.create_table('component_drawings',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('component_id', sa.Integer, sa.ForeignKey('components.id', ondelete='CASCADE'), nullable=False),
        sa.Column('drawing_file_id', sa.Integer, sa.ForeignKey('drawing_files.id'), nullable=False),
        sa.Column('is_active', sa.Boolean, nullable=False, server_default=sa.text('true')),
        sa.Column('linked_by', sa.Integer, sa.ForeignKey('users.id'), nullable=True),
        sa.Column('linked_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('superseded_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('superseded_by', sa.Integer, sa.ForeignKey('users.id'), nullable=True),
        sa.Column('reason', sa.Text, nullable=False, server_default=''),
        sa.Column('review_note', sa.Text, nullable=False, server_default=''))
    op.create_index('ix_component_drawings_component_id', 'component_drawings', ['component_id'])
    op.create_index('ix_component_drawings_drawing_file_id', 'component_drawings', ['drawing_file_id'])
    op.create_index('uq_component_active_drawing', 'component_drawings', ['component_id'], unique=True,
                    postgresql_where=sa.text('is_active'))


def downgrade():
    op.drop_table('component_drawings')
    op.drop_table('drawing_files')
    op.drop_table('drawing_folders')
