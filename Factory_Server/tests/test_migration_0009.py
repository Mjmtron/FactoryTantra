import os, subprocess, sys
from sqlalchemy import create_engine, text

BASE = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://tantra:tantra_dev_pw@localhost:5432/factory_tantra_test")


def test_0009_upgrade_downgrade_on_existing_installation():
    admin = create_engine(BASE.rsplit("/", 1)[0] + "/postgres", isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text("DROP DATABASE IF EXISTS factory_tantra_migtest"))
        c.execute(text("CREATE DATABASE factory_tantra_migtest"))
    url = BASE.rsplit("/", 1)[0] + "/factory_tantra_migtest"
    env = {**os.environ, "DATABASE_URL": url, "ALEMBIC_DATABASE_URL": url, "SECRET_KEY": "t"}
    r = subprocess.run([sys.executable, "tests/migration_0009_check.py"], env=env, capture_output=True, text=True)
    with admin.connect() as c:
        c.execute(text("DROP DATABASE IF EXISTS factory_tantra_migtest"))
    assert "MIGRATION_OK" in r.stdout, r.stdout + r.stderr
