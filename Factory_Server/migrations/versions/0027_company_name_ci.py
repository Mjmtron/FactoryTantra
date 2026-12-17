"""case-insensitive unique company names (stops simultaneous duplicates)"""
from alembic import op
import sqlalchemy as sa

revision = '0027'
down_revision = '0026'
branch_labels = depends_on = None


def upgrade():
    dupes = op.get_bind().execute(sa.text("select lower(name) from companies group by 1 having count(*) > 1")).fetchall()
    if dupes:
        raise RuntimeError("Rename these duplicate companies first: " + ", ".join(d[0] for d in dupes))
    op.create_index("uq_companies_name_ci", "companies", [sa.text("lower(name)")], unique=True)


def downgrade():
    op.drop_index("uq_companies_name_ci", "companies")
