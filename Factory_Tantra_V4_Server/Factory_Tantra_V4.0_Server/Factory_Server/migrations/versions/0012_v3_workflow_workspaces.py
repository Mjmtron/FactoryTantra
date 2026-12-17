"""v3.0: explicit step requirement/skip metadata, process->workspace key, extra job titles per employee (additive)

Revision ID: 0012
Revises: 0011
"""
from alembic import op
import sqlalchemy as sa

revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None

WORKSPACES = {"cad": ("designing", "nesting", "programming", "extraction", "cad"), "laser": ("laser cutting",),
              "bender": ("bending",), "buffer": ("buffing", "cleaning"), "packager": ("packaging",),
              "transporter": ("dispatching", "transport", "delivery")}


def upgrade():
    op.add_column('component_processes', sa.Column('requirement', sa.String(12), nullable=False, server_default='required'))
    op.add_column('component_processes', sa.Column('skip_reason', sa.Text, nullable=False, server_default=''))
    op.add_column('component_processes', sa.Column('skipped_by', sa.Integer, sa.ForeignKey('users.id'), nullable=True))
    op.add_column('component_processes', sa.Column('skipped_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('processes', sa.Column('workspace', sa.String(30), nullable=False, server_default=''))
    # Existing steps that were disabled before this version keep requirement='required' (we do not guess a reason).
    conn = op.get_bind()
    for key, names in WORKSPACES.items():
        for n in names:
            conn.execute(sa.text("UPDATE processes SET workspace = :k WHERE workspace = '' AND lower(name) = :n"), {"k": key, "n": n})
    op.create_table('employee_job_titles',
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('job_title_id', sa.Integer, sa.ForeignKey('job_titles.id', ondelete='CASCADE'), primary_key=True))


def downgrade():
    op.drop_table('employee_job_titles')
    op.drop_column('processes', 'workspace')
    for c in ('skipped_at', 'skipped_by', 'skip_reason', 'requirement'):
        op.drop_column('component_processes', c)
