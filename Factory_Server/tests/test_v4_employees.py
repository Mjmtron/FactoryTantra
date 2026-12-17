"""V4.0 employee lifecycle: deactivate / reactivate / archive / permanent delete."""
from datetime import datetime, timezone
from sqlalchemy import select
from app.models import AuditLog, ProductionLog, User, UserSession
from tests.conftest import login, make_user


def test_deactivate_blocks_login_and_revokes_sessions_then_reactivate_restores(client, H, users, db):
    emp = users["employee"]
    h_emp = H["employee"]
    assert client.get("/auth/me", headers=h_emp).status_code == 200
    r = client.post(f"/users/{emp.id}/deactivate", headers=H["admin"])
    assert r.status_code == 200 and r.json()["is_active"] is False and r.json()["deactivated_at"]
    assert client.get("/auth/me", headers=h_emp).status_code == 401                        # session revoked at once
    assert client.post("/auth/login", json={"username": "employee", "password": "Passw0rd!x"}).status_code in (401, 403)
    r = client.post(f"/users/{emp.id}/reactivate", headers=H["admin"])
    assert r.json()["is_active"] is True and r.json()["deactivated_at"] is None
    assert login(client, "employee")                                                         # same account, same identity
    assert db.get(User, emp.id).username == "employee"


def test_archive_only_after_deactivation_and_has_its_own_list(client, H, users):
    emp = users["employee"]
    assert client.post(f"/users/{emp.id}/archive", headers=H["admin"]).status_code == 409   # still active
    client.post(f"/users/{emp.id}/deactivate", headers=H["admin"])
    r = client.post(f"/users/{emp.id}/archive", headers=H["admin"])
    assert r.status_code == 200 and r.json()["archived"] is True
    names = lambda q: {u["username"] for u in client.get(f"/users{q}", headers=H["admin"]).json()}
    assert "employee" not in names("") and "employee" not in names("?status=deactivated")
    assert "employee" in names("?status=archived") and "employee" in names("?status=all")
    client.post(f"/users/{emp.id}/unarchive", headers=H["admin"])
    assert "employee" in names("?status=deactivated")
    assert client.get("/users?status=nope", headers=H["admin"]).status_code == 422


def test_reactivating_an_archived_account_restores_it_fully(client, H, users):
    emp = users["employee"]
    client.post(f"/users/{emp.id}/deactivate", headers=H["admin"])
    client.post(f"/users/{emp.id}/archive", headers=H["admin"])
    r = client.post(f"/users/{emp.id}/reactivate", headers=H["admin"]).json()
    assert r["is_active"] and not r["archived"]
    assert login(client, "employee")


def test_delete_allowed_for_account_without_history_and_is_audited(client, H, users, db):
    tmp = make_user(db, "mistake", "employee")
    c = client.get(f"/users/{tmp.id}/deletion-check", headers=H["admin"]).json()
    assert c["can_delete"] is True
    assert client.delete(f"/users/{tmp.id}", headers=H["admin"]).status_code == 204
    from sqlalchemy import func
    assert db.scalar(select(func.count()).select_from(User).where(User.username == "mistake")) == 0
    assert any(a.action == "user.delete" for a in db.scalars(select(AuditLog)))


def test_delete_blocked_with_history_explains_why_and_never_deactivates_silently(client, H, users, db):
    emp = users["employee"]
    db.add(AuditLog(user_id=emp.id, action="x", entity="y", entity_id="1", detail={}))
    db.commit()
    c = client.get(f"/users/{emp.id}/deletion-check", headers=H["admin"]).json()
    assert c["can_delete"] is False and "audit entries" in c["blockers"] and "Deactivate" in c["alternative"]
    r = client.delete(f"/users/{emp.id}", headers=H["admin"])
    assert r.status_code == 409 and "history" in r.json()["detail"]
    db.expire_all()
    assert db.get(User, emp.id).is_active is True                 # NOT silently deactivated
    assert db.scalar(select(AuditLog).where(AuditLog.user_id == emp.id)) is not None   # history untouched


def test_cannot_delete_self_or_last_owner(client, H, users):
    assert client.delete(f"/users/{users['owner'].id}", headers=H["owner"]).status_code == 409
    assert client.post(f"/users/{users['owner'].id}/deactivate", headers=H["admin"]).status_code in (403, 409)


def test_last_owner_cannot_be_deactivated_by_another_owner(client, H, users, db):
    other = make_user(db, "owner2", "owner")
    h2 = login(client, "owner2")
    assert client.post(f"/users/{users['owner'].id}/deactivate", headers=h2).status_code == 200
    r = client.post(f"/users/{other.id}/deactivate", headers=H["owner"])   # H['owner'] session was revoked -> 401; use owner2
    assert r.status_code in (401, 409)
    assert client.post(f"/users/{other.id}/deactivate", headers=h2).status_code == 409   # self
    r = client.patch(f"/users/{other.id}", json={"role": "employee"}, headers=h2)
    assert r.status_code == 409 and "only active owner" in r.json()["detail"]


def test_developer_account_needs_strong_password_and_is_owner_managed(client, H, users):
    weak = {"username": "devx", "password": "short1234", "full_name": "Dev X", "role": "developer"}
    assert client.post("/users", json=weak, headers=H["owner"]).status_code == 422
    assert client.post("/users", json={**weak, "password": "alllettersnodigits"}, headers=H["owner"]).status_code == 422
    ok = client.post("/users", json={**weak, "password": "Str0ngDevPassw0rd"}, headers=H["owner"])
    assert ok.status_code == 201 and ok.json()["role"] == "developer"
    perms = set(ok.json()["permissions"])
    assert any(p.startswith("dev.") for p in perms) and not ({"finance.read", "finance.write", "users.delete"} & perms)   # v4.3: operational, not owner-only
    assert client.post("/users", json={**weak, "username": "devy", "password": "Str0ngDevPassw0rd"}, headers=H["admin"]).status_code == 403


def test_promoting_to_developer_requires_new_password(client, H, users):
    uid = users["employee"].id
    assert client.patch(f"/users/{uid}", json={"role": "developer"}, headers=H["owner"]).status_code == 422
    r = client.patch(f"/users/{uid}", json={"role": "developer", "password": "Str0ngDevPassw0rd"}, headers=H["owner"])
    assert r.status_code == 200 and r.json()["role"] == "developer"


def test_migration_0017_roundtrip_keeps_users_and_drops_only_v4_objects(client, H, users):
    """V4.0 migration is additive: downgrading removes only error_events / drawing_aliases / the two user timestamps,
    and upgrading again keeps every user."""
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text
    from app.core.db import engine
    n = None
    with engine.begin() as c:
        n = c.execute(text("select count(*) from users")).scalar()
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0016")
    with engine.begin() as c:
        names = {r[0] for r in c.execute(text("select tablename from pg_tables where schemaname='public'"))}
        assert not names & {"error_events", "drawing_aliases"} and "users" in names
        assert c.execute(text("select count(*) from users")).scalar() == n
        cols = {r[0] for r in c.execute(text("select column_name from information_schema.columns where table_name='users'"))}
        assert not cols & {"archived_at", "deactivated_at"}
    command.upgrade(cfg, "head")
    with engine.begin() as c:
        assert c.execute(text("select version_num from alembic_version")).scalar() == __import__("tests.conftest", fromlist=["x"]).alembic_head()
        assert c.execute(text("select count(*) from users")).scalar() == n


def test_inactive_users_get_a_deactivation_timestamp_on_upgrade(client, H, users):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text
    from app.core.db import engine
    client.post(f"/users/{users['employee'].id}/deactivate", headers=H["admin"])
    with engine.begin() as c:
        c.execute(text("update users set deactivated_at = null where username='employee'"))
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0016")
    command.upgrade(cfg, "head")
    with engine.begin() as c:
        assert c.execute(text("select deactivated_at is not null from users where username='employee'")).scalar() is True
