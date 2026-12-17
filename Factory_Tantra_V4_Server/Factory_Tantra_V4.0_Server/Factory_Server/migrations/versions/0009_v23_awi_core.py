"""v2.3: XP ledger, production corrections, anomaly records (additive; no existing table is changed)

Revision ID: 0009
Revises: 0008
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'xp_transactions',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
        sa.Column('bucket', sa.String(10), nullable=False),
        sa.Column('kind', sa.String(15), nullable=False),
        sa.Column('amount', sa.Integer, nullable=False),
        sa.Column('production_log_id', sa.Integer, sa.ForeignKey('production_logs.id'), nullable=True),
        sa.Column('group_id', sa.String(36), nullable=True),
        sa.Column('reason', sa.Text, nullable=False, server_default=''),
        sa.Column('details', JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column('created_by', sa.Integer, sa.ForeignKey('users.id'), nullable=True),
        sa.Column('idempotency_key', sa.String(80), nullable=True, unique=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("bucket in ('earned','pending','bonus')", name='ck_xpt_bucket'),
        sa.CheckConstraint("kind in ('award','release','adjustment','reversal','bonus')", name='ck_xpt_kind'),
    )
    op.create_index('ix_xp_transactions_user_id', 'xp_transactions', ['user_id'])
    op.create_index('ix_xp_transactions_production_log_id', 'xp_transactions', ['production_log_id'])
    op.create_index('ix_xpt_user_bucket', 'xp_transactions', ['user_id', 'bucket'])
    op.execute("CREATE TRIGGER trg_xp_transactions_immutable BEFORE UPDATE OR DELETE ON xp_transactions "
               "FOR EACH ROW EXECUTE FUNCTION forbid_mutation();")

    # Opening balance: every employee keeps the XP they already have (the ledger then equals Employee.xp).
    op.execute("""
        INSERT INTO xp_transactions (user_id, bucket, kind, amount, reason, details, idempotency_key)
        SELECT e.user_id, 'earned', 'adjustment', e.xp, 'Opening balance carried over from V2.2',
               '{"migration": "0009"}'::jsonb, 'opening:' || e.user_id
        FROM employees e JOIN users u ON u.id = e.user_id JOIN roles r ON r.id = u.role_id
        WHERE e.xp > 0 AND r.name <> 'owner'
    """)

    op.create_table(
        'production_corrections',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('production_log_id', sa.Integer, sa.ForeignKey('production_logs.id'), nullable=False),
        sa.Column('component_process_id', sa.Integer, sa.ForeignKey('component_processes.id'), nullable=False),
        sa.Column('requested_by', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
        sa.Column('original_user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
        sa.Column('original_completed', sa.Integer, nullable=False),
        sa.Column('original_rejected', sa.Integer, nullable=False),
        sa.Column('corrected_completed', sa.Integer, nullable=False),
        sa.Column('corrected_rejected', sa.Integer, nullable=False),
        sa.Column('reason', sa.Text, nullable=False),
        sa.Column('error_class', sa.String(40), nullable=False),
        sa.Column('status', sa.String(12), nullable=False, server_default='pending'),
        sa.Column('decided_by', sa.Integer, sa.ForeignKey('users.id'), nullable=True),
        sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('decision_note', sa.Text, nullable=False, server_default=''),
        sa.Column('reversal_log_id', sa.Integer, sa.ForeignKey('production_logs.id'), nullable=True),
        sa.Column('xp_delta', sa.Integer, nullable=False, server_default='0'),
        sa.Column('material_adjustment_needed', sa.Boolean, nullable=False, server_default=sa.text('false')),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status in ('pending','approved','rejected')", name='ck_corr_status'),
        sa.CheckConstraint("corrected_completed >= 0 and corrected_rejected >= 0", name='ck_corr_nonneg'),
    )
    op.create_index('ix_production_corrections_production_log_id', 'production_corrections', ['production_log_id'])
    op.create_index('ix_production_corrections_component_process_id', 'production_corrections', ['component_process_id'])
    op.create_index('uq_corr_one_open_per_log', 'production_corrections', ['production_log_id'], unique=True,
                    postgresql_where=sa.text("status = 'pending'"))

    op.create_table(
        'anomaly_records',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('kind', sa.String(40), nullable=False),
        sa.Column('severity', sa.String(10), nullable=False, server_default='info'),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=True),
        sa.Column('production_log_id', sa.Integer, sa.ForeignKey('production_logs.id'), nullable=True),
        sa.Column('component_process_id', sa.Integer, sa.ForeignKey('component_processes.id'), nullable=True),
        sa.Column('message', sa.Text, nullable=False, server_default=''),
        sa.Column('details', JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column('status', sa.String(12), nullable=False, server_default='open'),
        sa.Column('reviewed_by', sa.Integer, sa.ForeignKey('users.id'), nullable=True),
        sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('review_note', sa.Text, nullable=False, server_default=''),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index('ix_anomaly_records_kind', 'anomaly_records', ['kind'])
    op.create_index('ix_anomaly_records_user_id', 'anomaly_records', ['user_id'])
    op.create_index('ix_anomaly_records_status', 'anomaly_records', ['status'])


def downgrade():
    # Reversible, but it DROPS the three v2.3 tables (XP ledger history included): back up first.
    op.drop_table('anomaly_records')
    op.drop_table('production_corrections')
    op.execute("DROP TRIGGER IF EXISTS trg_xp_transactions_immutable ON xp_transactions")
    op.drop_table('xp_transactions')
