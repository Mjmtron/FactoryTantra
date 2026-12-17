"""v3.1: per-part bending flag, deletable workflow history of a deleted part, freed numbers of removed orders (additive)

Revision ID: 0015
Revises: 0014

What changes
  * components.bending_required / bending_source  - bending is an explicit, per-part setting (backfilled from existing steps).
  * suborders.original_suborder_number            - the customer-facing number of a sub-order whose order was removed/archived.
  * workflow_history trigger                      - the table stays append-only for UPDATE and for a direct DELETE, but its rows
                                                    may disappear together with the component they describe (ON DELETE CASCADE).
                                                    Before this, EVERY order with parts failed to delete (each part owns history).
  * FKs excel_import_sessions.order_id -> SET NULL, task_contributions / assignment_overrides -> CASCADE
                                                    (order-specific bookkeeping, not ledgers).
  * Data fix: sub-orders of already archived ('removed') orders get a '~removed-<id>' number, so their numbers can be used again.
Nothing is deleted. production_logs / inventory_transactions / production_corrections stay protected (NO ACTION).
"""
from alembic import op
import sqlalchemy as sa

revision = '0015'
down_revision = '0014'
branch_labels = None
depends_on = None


def _refk(table, col, ref, name, ondelete):
    op.drop_constraint(name, table, type_='foreignkey')
    op.create_foreign_key(name, table, ref.split('.')[0], [col], [ref.split('.')[1]], ondelete=ondelete)


def upgrade():
    op.add_column('components', sa.Column('bending_required', sa.Boolean, nullable=False, server_default=sa.false()))
    op.add_column('components', sa.Column('bending_source', sa.String(12), nullable=False, server_default='default'))
    op.add_column('suborders', sa.Column('original_suborder_number', sa.String(60), nullable=True))
    conn = op.get_bind()

    # 1. existing parts: bending is required where an enabled, required bending step exists today
    conn.execute(sa.text("""
        UPDATE components c SET bending_required = TRUE, bending_source = 'migrated'
        WHERE EXISTS (SELECT 1 FROM component_processes cp JOIN processes p ON p.id = cp.process_id
                      WHERE cp.component_id = c.id AND cp.is_enabled AND cp.requirement = 'required'
                        AND (p.workspace = 'bender' OR lower(p.name) = 'bending' OR p.config ->> 'kind' = 'bending'))"""))

    # 2. numbers held by sub-orders of already archived orders are released (the order itself was renamed in v2.2)
    conn.execute(sa.text("""
        UPDATE suborders s SET original_suborder_number = s.suborder_number,
               suborder_number = left(s.suborder_number, 40) || '~removed-' || s.id::text
        FROM orders o WHERE o.id = s.order_id AND o.status = 'removed' AND s.original_suborder_number IS NULL
          AND s.suborder_number NOT LIKE '%~removed-%'"""))

    # 3. workflow_history: still append-only, but may be removed together with its component
    op.execute("""
    CREATE OR REPLACE FUNCTION workflow_history_guard() RETURNS trigger AS $$
    BEGIN
        IF TG_OP = 'DELETE' AND NOT EXISTS (SELECT 1 FROM components WHERE id = OLD.component_id) THEN
            RETURN OLD;      -- the component is already gone: this is the ON DELETE CASCADE of its own history
        END IF;
        RAISE EXCEPTION '% is append-only (immutable ledger)', TG_TABLE_NAME;
    END;
    $$ LANGUAGE plpgsql;
    """)
    op.execute("DROP TRIGGER IF EXISTS trg_workflow_history_immutable ON workflow_history")
    op.execute("CREATE TRIGGER trg_workflow_history_immutable BEFORE UPDATE OR DELETE ON workflow_history "
               "FOR EACH ROW EXECUTE FUNCTION workflow_history_guard();")

    # 4. order-specific bookkeeping follows its order
    _refk('excel_import_sessions', 'order_id', 'orders.id', 'excel_import_sessions_order_id_fkey', 'SET NULL')
    _refk('task_contributions', 'component_process_id', 'component_processes.id', 'task_contributions_component_process_id_fkey', 'CASCADE')
    _refk('assignment_overrides', 'component_process_id', 'component_processes.id', 'assignment_overrides_component_process_id_fkey', 'CASCADE')


def downgrade():
    _refk('assignment_overrides', 'component_process_id', 'component_processes.id', 'assignment_overrides_component_process_id_fkey', None)
    _refk('task_contributions', 'component_process_id', 'component_processes.id', 'task_contributions_component_process_id_fkey', None)
    _refk('excel_import_sessions', 'order_id', 'orders.id', 'excel_import_sessions_order_id_fkey', None)
    op.execute("DROP TRIGGER IF EXISTS trg_workflow_history_immutable ON workflow_history")
    op.execute("CREATE TRIGGER trg_workflow_history_immutable BEFORE UPDATE OR DELETE ON workflow_history "
               "FOR EACH ROW EXECUTE FUNCTION forbid_mutation();")
    op.execute("DROP FUNCTION IF EXISTS workflow_history_guard()")
    # numbers of archived sub-orders are given back so a later re-upgrade is idempotent
    op.get_bind().execute(sa.text("UPDATE suborders SET suborder_number = original_suborder_number "
                                  "WHERE original_suborder_number IS NOT NULL "
                                  "AND NOT EXISTS (SELECT 1 FROM suborders x WHERE x.suborder_number = suborders.original_suborder_number)"))
    op.drop_column('suborders', 'original_suborder_number')
    op.drop_column('components', 'bending_source')
    op.drop_column('components', 'bending_required')
