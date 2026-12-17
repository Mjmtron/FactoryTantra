"""Test harness: uses a dedicated PostgreSQL database (never the real one). Schema comes from the REAL
Alembic migrations, so migration bugs are caught by the test suite too."""
import os

os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://tantra:tantra_dev_pw@localhost:5432/factory_tantra_test")
os.environ["ALEMBIC_DATABASE_URL"] = os.environ["DATABASE_URL"]
os.environ["SECRET_KEY"] = "test-secret"
os.environ["BCRYPT_ROUNDS"] = "4"  # fast hashing for tests only
os.environ["TANTRA_ALLOW_INSECURE_SECRET"] = "1"   # tests use a short key on purpose; production refuses it (test_v43_security)
os.environ["ENABLE_API_DOCS"] = "true"   # the route-sweep tests read /openapi.json; production default is OFF (see test_v43_security)

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.db import SessionLocal, engine
from app.core.security import hash_password


@pytest.fixture(scope="session", autouse=True)
def _migrate():
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def _clean():
    with engine.begin() as c:
        names = [r[0] for r in c.execute(text(
            "select tablename from pg_tables where schemaname='public' and tablename <> 'alembic_version'"))]
        c.execute(text("TRUNCATE " + ",".join(names) + " RESTART IDENTITY CASCADE"))
    yield


@pytest.fixture()
def client():
    from app.api.auth import limiter
    from app.main import app
    limiter.enabled = False
    with TestClient(app) as c:  # runs lifespan -> seeds roles/permissions/processes
        yield c


@pytest.fixture()
def db():
    with SessionLocal() as s:
        yield s


def make_user(db, username, role="employee", password="Passw0rd!x", full_name=None, department_id=None):
    from sqlalchemy import select
    from app.models import Employee, Role, User
    r = db.scalar(select(Role).where(Role.name == role))
    u = User(username=username, password_hash=hash_password(password), full_name=full_name or username.title(),
             role_id=r.id)
    u.employee = Employee(department_id=department_id)
    db.add(u)
    db.commit()
    return u


@pytest.fixture()
def users(client, db):
    """One user per default role, all with password Passw0rd!x"""
    return {r: make_user(db, r, r) for r in ("owner", "admin", "employee")}


def login(client, username, password="Passw0rd!x"):
    r = client.post("/auth/login", json={"username": username, "password": password, "device_name": "pytest"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def H(client, users):
    """Auth headers by role name: H['owner'], H['employee'] ..."""
    return {name: login(client, name) for name in users}


@pytest.fixture()
def legacy_xp():
    """v3.1 makes ORDER-based XP the default. Suites that verify the older per-piece XP modes (kept for compatibility) pin the
    mode explicitly through this fixture."""
    from app.models import AppSetting
    with SessionLocal() as s:
        s.merge(AppSetting(key="xp_mode", value="legacy"))
        s.commit()
    yield


def alembic_head() -> str:
    """The newest migration revision in the code (tests compare the database against this instead of a hard-coded number)."""
    from alembic.script import ScriptDirectory
    return ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()
