"""Alembic env: DB URL comes from app settings (.env), never from alembic.ini."""
import os
from alembic import context
from sqlalchemy import create_engine, pool
from app.core.config import get_settings
from app.core.db import Base
import app.models  # noqa: F401  (register tables)

config = context.config
target_metadata = Base.metadata
URL = os.environ.get("ALEMBIC_DATABASE_URL") or get_settings().database_url


def run_migrations_offline():
    context.configure(url=URL, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    engine = create_engine(URL, poolclass=pool.NullPool)
    with engine.connect() as conn:
        context.configure(connection=conn, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
