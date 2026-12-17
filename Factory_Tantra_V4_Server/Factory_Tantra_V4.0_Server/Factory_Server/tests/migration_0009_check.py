"""Run as a subprocess by test_migration_0009.py against a throw-away database: upgrade to 0008, insert an
'existing installation' with XP, upgrade to 0009, verify nothing was lost, downgrade, upgrade again."""
import os, sys
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

url = os.environ["ALEMBIC_DATABASE_URL"]
cfg = Config("alembic.ini")
command.upgrade(cfg, "0008")
eng = create_engine(url)
with eng.begin() as c:
    c.execute(text("INSERT INTO roles (name, rank, is_system) VALUES ('owner',100,true),('employee',10,true)"))
    rid = {r[0]: r[1] for r in c.execute(text("SELECT name, id FROM roles"))}
    for i, (name, role, xp) in enumerate([("boss", "owner", 500), ("rahul", "employee", 340), ("newbie", "employee", 0)], 1):
        c.execute(text("INSERT INTO users (id, username, password_hash, full_name, role_id, is_active, must_change_password, failed_logins) "
                       "VALUES (:i,:n,'x',:n,:r,true,false,0)"), {"i": i, "n": name, "r": rid[role]})
        c.execute(text("INSERT INTO employees (user_id, xp, level, streak_days, workstation, phone) VALUES (:i,:x,1,0,'','')"), {"i": i, "x": xp})
command.upgrade(cfg, "0009")
with eng.begin() as c:
    rows = c.execute(text("SELECT user_id, bucket, amount FROM xp_transactions ORDER BY user_id")).all()
    assert rows == [(2, "earned", 340)], rows            # owner (no XP) and zero-XP users get no opening row
    assert c.execute(text("SELECT xp FROM employees WHERE user_id=2")).scalar() == 340
    assert c.execute(text("SELECT count(*) FROM employees")).scalar() == 3
command.downgrade(cfg, "0008")
with eng.begin() as c:
    assert c.execute(text("SELECT to_regclass('xp_transactions')")).scalar() is None
    assert c.execute(text("SELECT xp FROM employees WHERE user_id=2")).scalar() == 340   # existing data untouched
command.upgrade(cfg, "0009")
command.upgrade(cfg, "head")                      # 0010 skills tables on top
with eng.begin() as c:
    assert c.execute(text("SELECT to_regclass('skill_profiles')")).scalar() is not None
    assert c.execute(text("SELECT count(*) FROM xp_transactions")).scalar() == 1      # XP ledger untouched
command.downgrade(cfg, "0009")
with eng.begin() as c:
    assert c.execute(text("SELECT to_regclass('skill_profiles')")).scalar() is None
    assert c.execute(text("SELECT count(*) FROM xp_transactions")).scalar() == 1
command.upgrade(cfg, "head")
print("MIGRATION_OK")
