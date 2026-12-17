"""v2.2: removable orders / stock / machines, editable + unsendable messages, retention support

Additive only. Existing rows are never changed except by the server_default of the new columns.

Revision ID: 0008
Revises: 0007
"""
from alembic import op
import sqlalchemy as sa

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade():
    # orders: soft removal (status 'removed' + who/why/previous status) for orders that have production history
    op.add_column('orders', sa.Column('removed_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('orders', sa.Column('removed_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True))
    op.add_column('orders', sa.Column('removed_reason', sa.Text(), nullable=False, server_default=''))
    op.add_column('orders', sa.Column('previous_status', sa.String(30), nullable=True))
    op.add_column('orders', sa.Column('original_order_number', sa.String(50), nullable=True))
    # stock items: archive instead of delete when a ledger exists (the ledger is immutable)
    op.add_column('inventory_items', sa.Column('is_archived', sa.Boolean(), nullable=False, server_default=sa.text('false')))
    op.add_column('inventory_items', sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True))
    # machines: retire instead of delete when production history names the machine
    op.add_column('machines', sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.text('true')))
    # notifications: group copies of one message so the sender can edit / unsend it for everybody
    op.add_column('notifications', sa.Column('message_id', sa.String(36), nullable=True))
    op.add_column('notifications', sa.Column('sender_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True))
    op.add_column('notifications', sa.Column('edited_at', sa.DateTime(timezone=True), nullable=True))
    op.create_index('ix_notifications_message_id', 'notifications', ['message_id'])
    op.create_index('ix_notifications_sender_id', 'notifications', ['sender_id'])
    op.create_index('ix_notifications_user_read', 'notifications', ['user_id', 'is_read'])
    # retention scans
    op.create_index('ix_user_sessions_created_at', 'user_sessions', ['created_at'])
    op.create_index('ix_excel_import_sessions_created_at', 'excel_import_sessions', ['created_at'])


def downgrade():
    op.drop_index('ix_excel_import_sessions_created_at', table_name='excel_import_sessions')
    op.drop_index('ix_user_sessions_created_at', table_name='user_sessions')
    op.drop_index('ix_notifications_user_read', table_name='notifications')
    op.drop_index('ix_notifications_sender_id', table_name='notifications')
    op.drop_index('ix_notifications_message_id', table_name='notifications')
    for c in ('edited_at', 'sender_id', 'message_id'):
        op.drop_column('notifications', c)
    op.drop_column('machines', 'is_active')
    op.drop_column('inventory_items', 'archived_at')
    op.drop_column('inventory_items', 'is_archived')
    for c in ('original_order_number', 'previous_status', 'removed_reason', 'removed_by', 'removed_at'):
        op.drop_column('orders', c)
