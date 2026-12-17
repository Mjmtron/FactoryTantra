"""V4.3: works_on_floor - lets an Owner/Developer account also take part in production. Additive, default false.

Revision ID: 0024
Revises: 0023
"""
import sqlalchemy as sa
from alembic import op

revision = '0024'
down_revision = '0023'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('employees', sa.Column('works_on_floor', sa.Boolean(), nullable=False, server_default=sa.text('false')))


def downgrade():
    op.drop_column('employees', 'works_on_floor')
