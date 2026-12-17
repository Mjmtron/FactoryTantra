"""V4.0: developer error log, drawing aliases, employee archive timestamps.

Revision ID: 0017
Revises: 0016
Additive only: no existing table loses a column or a row. The `developer` role and its dev.* permissions are
created idempotently at server start-up by seed_defaults (grants are data, not schema).
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0017'
down_revision = '0016'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'error_events',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('category', sa.String(30), nullable=False),          # api|database|worker|drawing_scan|excel_import|application
        sa.Column('request_id', sa.String(40), nullable=False, server_default=''),
        sa.Column('method', sa.String(10), nullable=False, server_default=''),
        sa.Column('path', sa.String(300), nullable=False, server_default=''),
        sa.Column('status_code', sa.Integer, nullable=True),
        sa.Column('exc_type', sa.String(120), nullable=False, server_default=''),
        sa.Column('message', sa.Text, nullable=False, server_default=''),
        sa.Column('traceback', sa.Text, nullable=False, server_default=''),  # already redacted before storage
        sa.Column('user_id', sa.Integer, nullable=True),
    )
    op.create_index('ix_error_events_created', 'error_events', ['created_at'])
    op.create_index('ix_error_events_category', 'error_events', ['category'])

    op.create_table(
        'drawing_aliases',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('kind', sa.String(10), nullable=False),               # company|product|variant
        sa.Column('alias', sa.String(300), nullable=False),
        sa.Column('alias_key', sa.String(300), nullable=False),
        sa.Column('canonical', sa.String(300), nullable=False),
        sa.Column('canonical_key', sa.String(300), nullable=False),
        sa.Column('created_by', sa.Integer, sa.ForeignKey('users.id'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("kind in ('company','product','variant')", name='ck_drawing_alias_kind'),
        sa.UniqueConstraint('kind', 'alias_key', name='uq_drawing_alias_kind_key'),
    )
    op.create_index('ix_drawing_aliases_canonical', 'drawing_aliases', ['kind', 'canonical_key'])

    op.add_column('users', sa.Column('deactivated_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('users', sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True))
    # Accounts that are already inactive keep their state; the timestamp is unknown, so use the last update.
    op.execute("UPDATE users SET deactivated_at = updated_at WHERE is_active = false AND deactivated_at IS NULL")


def downgrade():
    op.drop_column('users', 'archived_at')
    op.drop_column('users', 'deactivated_at')
    op.drop_index('ix_drawing_aliases_canonical', 'drawing_aliases')
    op.drop_table('drawing_aliases')
    op.drop_index('ix_error_events_category', 'error_events')
    op.drop_index('ix_error_events_created', 'error_events')
    op.drop_table('error_events')
