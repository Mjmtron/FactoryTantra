"""V4.1: departments get a description.

Revision ID: 0020
Revises: 0019
Additive: one nullable-safe column with an empty default; no data changes.
"""
import sqlalchemy as sa
from alembic import op

revision = '0020'
down_revision = '0019'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('departments', sa.Column('description', sa.String(500), nullable=False, server_default=''))


def downgrade():
    op.drop_column('departments', 'description')
