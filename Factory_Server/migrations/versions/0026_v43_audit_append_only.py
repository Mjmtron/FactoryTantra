"""V4.3: audit_logs becomes append-only at the DATABASE level (like xp_transactions / production_logs).

UPDATE is never allowed; DELETE is allowed only inside a retention run that sets tantra.allow_audit_purge (off by default:
RETENTION_AUDIT_DAYS=0 keeps the audit trail forever). Existing rows are untouched.

Revision ID: 0026
Revises: 0025
"""
from alembic import op

revision = '0026'
down_revision = '0025'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE OR REPLACE FUNCTION tantra_audit_guard() RETURNS trigger AS $$
        BEGIN
          IF TG_OP = 'DELETE' AND current_setting('tantra.allow_audit_purge', true) = 'on' THEN
            RETURN OLD;
          END IF;
          RAISE EXCEPTION 'audit_logs is append-only (% is not allowed)', TG_OP;
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.execute("CREATE TRIGGER trg_audit_logs_append_only BEFORE UPDATE OR DELETE ON audit_logs "
               "FOR EACH ROW EXECUTE FUNCTION tantra_audit_guard()")


def downgrade():
    op.execute("DROP TRIGGER IF EXISTS trg_audit_logs_append_only ON audit_logs")
    op.execute("DROP FUNCTION IF EXISTS tantra_audit_guard()")
