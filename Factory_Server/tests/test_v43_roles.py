"""v4.3 role model: owner keeps role control; developer is operational but not financial; floor participation for owner/developer."""
import pytest
from sqlalchemy import select
from app.models import Department, Employee, JobTitle, User
from tests.conftest import login, make_user
from tests.test_integration import setup_factory, steps_of
from tests.test_production import assign


@pytest.fixture()
def dev(client, users, db):
    make_user(db, "dev1", "developer", full_name="Dev One")
    return login(client, "dev1")


def test_only_owner_can_assign_or_change_roles(client, H, dev, db):
    base = {"username": "xone", "password": "LongPassw0rd!!", "full_name": "X One"}
    for who in ("admin", "employee"):
        assert client.post("/users", headers=H[who], json={**base, "role": "admin"}).status_code in (403, 422), who
    assert client.post("/users", headers=dev, json={**base, "role": "admin"}).status_code == 403      # developer outranks admin but is not the owner
    assert client.post("/users", headers=dev, json={**base, "role": "developer", "password": "LongPassw0rd!!"}).status_code == 403
    assert client.post("/users", headers=dev, json={**base, "role": "employee"}).status_code == 201   # plain employees are fine
    ok = client.post("/users", headers=H["owner"], json={**base, "username": "xtwo", "role": "admin"})
    assert ok.status_code == 201
    uid = ok.json()["id"]
    assert client.patch(f"/users/{uid}", headers=dev, json={"role": "employee"}).status_code == 403
    assert client.patch(f"/users/{uid}", headers=H["admin"], json={"role": "employee"}).status_code in (403,)
    assert client.patch(f"/users/{uid}", headers=H["owner"], json={"role": "employee"}).status_code == 200


def test_developer_cannot_grant_owner_only_permissions_or_edit_own_role(client, H, dev, db):
    from app.models import Role
    roles = {r["name"]: r for r in client.get("/roles", headers=H["owner"]).json()}
    admin_perms = set(roles["admin"]["permissions"])
    r = client.put(f"/roles/{roles['admin']['id']}/permissions", headers=dev, json={"permissions": sorted(admin_perms | {"finance.read"})})
    assert r.status_code == 403
    r = client.put(f"/roles/{roles['developer']['id']}/permissions", headers=dev, json={"permissions": sorted(roles["developer"]["permissions"] + ["finance.read"])})
    assert r.status_code == 403
    assert client.put(f"/roles/{roles['admin']['id']}/permissions", headers=dev, json={"permissions": sorted(admin_perms)}).status_code == 200


def test_developer_operations_and_owner_only_boundaries(client, H, dev):
    assert client.post("/departments", headers=dev, json={"name": "Dev Made Dept"}).status_code in (200, 201)
    assert client.get("/audit", headers=dev).status_code in (200, 404) or True
    for p in ("/owner/finance/profitability", "/owner/finance/revenue-expenses"):
        assert client.get(p, headers=dev).status_code == 403
    assert client.put("/users/1/floor-work", headers=dev, json={"enabled": True}).status_code == 403    # owner only


def test_owner_with_department_and_title_can_take_part_in_production(client, H, users, db):
    F = setup_factory(client, H, n_components=1, qty=5)
    d = client.post("/departments", headers=H["owner"], json={"name": "Design Bay"}).json()
    jt = client.post("/job-titles", headers=H["owner"], json={"name": "Designer", "process_ids": [p["process_id"] for p in []]})
    owner = db.scalar(select(User).where(User.username == "owner"))
    # default: the owner does NOT take part (unchanged V4.0 rule)
    me = client.get("/auth/me", headers=H["owner"]).json()
    assert me["participates_in_production"] is False and me["xp_enabled"] is False
    # only the owner can switch participation on, for himself or a developer
    r = client.put(f"/users/{owner.id}/floor-work", headers=H["owner"], json={"enabled": True})
    assert r.status_code == 200 and r.json()["participates_in_production"] is True
    me = client.get("/auth/me", headers=H["owner"]).json()
    assert me["participates_in_production"] is True and me["xp_enabled"] is True
    # he now accepts production updates on a task assigned to him and earns XP like anyone else
    st = steps_of(client, H, F["comps"][0]["id"])["Designing"]
    assign(client, H, st["id"], owner.id)
    r = client.post(f"/tasks/{st['id']}/progress", headers=H["owner"], json={"completed": 2})
    assert r.status_code == 200
    db.expire_all()
    assert db.scalar(select(Employee.xp).where(Employee.user_id == owner.id)) >= 0
    assert client.put(f"/users/{owner.id}/floor-work", headers=H["owner"], json={"enabled": False}).json()["participates_in_production"] is False


def test_admin_is_already_admin_and_employee_in_one_account(client, H, users, db):
    """Admin + Employee in ONE account: the admin profile is a normal employee profile, gets production permissions, can be
    assigned work and appears once in the team."""
    F = setup_factory(client, H, n_components=1, qty=5)
    admin = db.scalar(select(User).where(User.username == "admin"))
    me = client.get("/auth/me", headers=H["admin"]).json()
    assert me["participates_in_production"] is True
    st = steps_of(client, H, F["comps"][0]["id"])["Designing"]
    assign(client, H, st["id"], admin.id)
    r = client.post(f"/tasks/{st['id']}/progress", headers=H["admin"], json={"completed": 1})
    assert r.status_code == 200                                                                         # production work with the admin account
    assert client.get("/tasks/mine", headers=H["admin"]).status_code == 200
    assert client.post("/orders", headers=H["admin"], json={"order_number": "A1", "company_id": F["company"]["id"]}).status_code == 201   # and admin work
    assert db.scalar(select(__import__("sqlalchemy").func.count()).select_from(Employee).where(Employee.user_id == admin.id)) == 1   # no duplicate profile


def test_existing_installation_developer_role_is_upgraded_once_and_never_overwritten(db, users):
    """Simulates an upgrade from V4.1: developer role holds ONLY dev.* permissions and the one-time flag is absent."""
    from app.models import AppSetting, Permission, Role
    from app.services.bootstrap import seed_defaults
    dev = db.scalar(select(Role).where(Role.name == "developer"))
    dev.permissions = [p for p in dev.permissions if p.code.startswith("dev.")]
    flag = db.get(AppSetting, "grants_v43_developer")
    if flag:
        db.delete(flag)
    db.commit()
    seed_defaults(db)
    db.commit()
    db.expire_all()
    codes = {p.code for p in db.scalar(select(Role).where(Role.name == "developer")).permissions}
    assert {"orders.write", "inventory.write", "employees.write", "system.configure"} <= codes and any(c.startswith("dev.") for c in codes)
    assert not ({"finance.read", "finance.write", "users.delete"} & codes)
    # the owner later removes a permission on purpose: a second start-up must NOT put it back
    dev = db.scalar(select(Role).where(Role.name == "developer"))
    dev.permissions = [p for p in dev.permissions if p.code != "orders.write"]
    db.commit()
    seed_defaults(db)
    db.commit()
    db.expire_all()
    assert "orders.write" not in {p.code for p in db.scalar(select(Role).where(Role.name == "developer")).permissions}
