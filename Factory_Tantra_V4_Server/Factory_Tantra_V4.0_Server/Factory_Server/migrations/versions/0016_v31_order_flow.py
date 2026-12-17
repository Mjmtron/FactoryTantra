"""v3.1 order flow: order events (timeline + whole-order updates), order-based XP awards, grouped/idempotent notifications,
secure QR part labels, inspection records, drawing-folder <-> order link, per-process update mode (additive only)

Revision ID: 0016
Revises: 0015

What changes (nothing is dropped, nothing is rewritten, no row is deleted):
  * order_events        - readable chronological history of an order (stage started / updated / completed / handed over /
                          inspection ...). One consolidated row per whole-order update. event_key makes events idempotent.
  * order_xp_awards     - who earned how much XP for which (order, stage) milestone and why (audit of the ledger rows).
  * notifications       - group_key / group_count / updated_at / event_key: one notification per (order, stage) that is updated
                          in place instead of N copies; (user, event_key) is unique so a replayed event never notifies twice.
  * part_labels         - unguessable QR token per part of an order (one label per part, never per piece).
  * inspections         - append-only inspection history per part (a trigger forbids UPDATE; rows disappear only with their part).
  * drawing_folders     - label, order_id, path_key, last_verified_at, verify_state.
  * processes.config    - update_mode (whole_order / individual) is filled in for the standard stages where it is not set yet.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0016'
down_revision = '0015'
branch_labels = None
depends_on = None

WHOLE = ('nesting', 'laser cutting', 'dispatching', 'transportation', 'transport')
INDIV = ('bending', 'buffing', 'packaging')


def upgrade():
    op.create_table(
        'order_events',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('order_id', sa.Integer, sa.ForeignKey('orders.id', ondelete='CASCADE'), nullable=False),
        sa.Column('process_id', sa.Integer, sa.ForeignKey('processes.id'), nullable=True),
        sa.Column('component_id', sa.Integer, sa.ForeignKey('components.id', ondelete='SET NULL'), nullable=True),
        sa.Column('kind', sa.String(30), nullable=False),
        sa.Column('actor_user_id', sa.Integer, sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('whole_order', sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column('summary', postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column('remarks', sa.Text, nullable=False, server_default=''),
        sa.Column('event_key', sa.String(160), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index('ix_order_events_order_created', 'order_events', ['order_id', 'created_at'])
    op.create_index('uq_order_events_key', 'order_events', ['event_key'], unique=True, postgresql_where=sa.text('event_key IS NOT NULL'))

    op.create_table(
        'order_xp_awards',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('order_id', sa.Integer, sa.ForeignKey('orders.id', ondelete='CASCADE'), nullable=False),
        sa.Column('process_id', sa.Integer, sa.ForeignKey('processes.id'), nullable=False),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
        sa.Column('share_pct', sa.Numeric(6, 2), nullable=False),
        sa.Column('pieces', sa.Integer, nullable=False, server_default='0'),
        sa.Column('parts', sa.Integer, nullable=False, server_default='0'),
        sa.Column('xp', sa.Integer, nullable=False),
        sa.Column('details', postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('order_id', 'process_id', 'user_id', name='uq_order_xp_once'),
    )

    op.add_column('notifications', sa.Column('group_key', sa.String(160), nullable=True))
    op.add_column('notifications', sa.Column('group_count', sa.Integer, nullable=False, server_default='1'))
    op.add_column('notifications', sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('notifications', sa.Column('event_key', sa.String(200), nullable=True))
    op.create_index('ix_notifications_group', 'notifications', ['user_id', 'group_key'])
    op.create_index('uq_notifications_user_event', 'notifications', ['user_id', 'event_key'], unique=True,
                    postgresql_where=sa.text('event_key IS NOT NULL'))

    op.create_table(
        'part_labels',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('order_id', sa.Integer, sa.ForeignKey('orders.id', ondelete='CASCADE'), nullable=False),
        sa.Column('component_id', sa.Integer, sa.ForeignKey('components.id', ondelete='CASCADE'), nullable=False),
        sa.Column('token', sa.String(32), nullable=False),
        sa.Column('alias_of_id', sa.Integer, sa.ForeignKey('part_labels.id', ondelete='SET NULL'), nullable=True),
        sa.Column('created_by', sa.Integer, sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('print_count', sa.Integer, nullable=False, server_default='0'),
        sa.Column('last_printed_at', sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint('component_id', name='uq_part_label_component'),
        sa.UniqueConstraint('token', name='uq_part_label_token'),
    )
    op.create_index('ix_part_labels_order', 'part_labels', ['order_id'])

    op.create_table(
        'inspections',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('component_id', sa.Integer, sa.ForeignKey('components.id', ondelete='CASCADE'), nullable=False),
        sa.Column('result', sa.String(20), nullable=False),
        sa.Column('inspector_id', sa.Integer, sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('remarks', sa.Text, nullable=False, server_default=''),
        sa.Column('rework_instructions', sa.Text, nullable=False, server_default=''),
        sa.Column('quantity_checked', sa.Integer, nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("result in ('passed','failed','rework_required')", name='ck_inspection_result'),
    )
    op.create_index('ix_inspections_component', 'inspections', ['component_id', 'id'])
    op.execute("""
    CREATE OR REPLACE FUNCTION inspections_guard() RETURNS trigger AS $$
    BEGIN
        RAISE EXCEPTION 'inspections is append-only: record a new inspection instead of editing one';
    END;
    $$ LANGUAGE plpgsql;
    """)
    op.execute("CREATE TRIGGER trg_inspections_no_update BEFORE UPDATE ON inspections "
               "FOR EACH ROW EXECUTE FUNCTION inspections_guard();")

    op.add_column('drawing_folders', sa.Column('label', sa.String(200), nullable=False, server_default=''))
    op.add_column('drawing_folders', sa.Column('order_id', sa.Integer, sa.ForeignKey('orders.id', ondelete='SET NULL'), nullable=True))
    op.add_column('drawing_folders', sa.Column('path_key', sa.String(1000), nullable=False, server_default=''))
    op.add_column('drawing_folders', sa.Column('last_verified_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('drawing_folders', sa.Column('verify_state', sa.String(20), nullable=False, server_default=''))
    op.create_index('ix_drawing_folders_order', 'drawing_folders', ['order_id'])
    op.create_index('ix_drawing_folders_path_key', 'drawing_folders', ['path_key'])
    conn = op.get_bind()
    conn.execute(sa.text("UPDATE drawing_folders SET path_key = lower(rtrim(replace(path, '\\', '/'), '/')) WHERE path_key = ''"))

    # standard stages get their default update mode; anything the owner already configured is left untouched
    for names, mode in ((WHOLE, 'whole_order'), (INDIV, 'individual')):
        conn.execute(sa.text(
            "UPDATE processes SET config = COALESCE(config, '{}'::jsonb) || jsonb_build_object('update_mode', CAST(:m AS text)) "
            "WHERE lower(name) = ANY(:names) AND NOT (COALESCE(config, '{}'::jsonb) ? 'update_mode')"),
            {'m': mode, 'names': list(names)})


def downgrade():
    op.drop_index('ix_drawing_folders_path_key', 'drawing_folders')
    op.drop_index('ix_drawing_folders_order', 'drawing_folders')
    for c in ('verify_state', 'last_verified_at', 'path_key', 'order_id', 'label'):
        op.drop_column('drawing_folders', c)
    op.execute("DROP TRIGGER IF EXISTS trg_inspections_no_update ON inspections")
    op.execute("DROP FUNCTION IF EXISTS inspections_guard()")
    op.drop_table('inspections')
    op.drop_table('part_labels')
    op.drop_index('uq_notifications_user_event', 'notifications')
    op.drop_index('ix_notifications_group', 'notifications')
    for c in ('event_key', 'updated_at', 'group_count', 'group_key'):
        op.drop_column('notifications', c)
    op.drop_table('order_xp_awards')
    op.drop_table('order_events')
    # processes.config.update_mode is left in place: it is harmless data and may have been edited by the owner
