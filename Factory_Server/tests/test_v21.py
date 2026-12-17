"""v2.1 Phase 1: three roles + supervisor migration, employee preferences/availability, self-claiming (incl. a real
concurrency race), improved assignment, task cancel/reschedule and audit history."""
from concurrent.futures import ThreadPoolExecutor
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from app.core.db import SessionLocal, engine
from tests.conftest import login
from tests.test_integration import setup_factory, steps_of
from tests.test_staff import employee, procs, set_xp, title


# ------------------------------------------------------------------------------ roles + migration
def test_exactly_four_roles(client, H):   # V4.0 added the Developer role to owner/admin/employee
    names = {r["name"] for r in client.get("/roles", headers=H["owner"]).json()}
    assert names == {"owner", "admin", "employee", "developer"}


def test_supervisor_migration_preserves_everything():
    """Real migration test: build a 0003-era database containing a supervisor, upgrade to 0004, check nothing was lost."""
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0003")
    try:
        with engine.begin() as c:
            c.execute(text("insert into roles (id,name,rank,is_system) values (1,'worker',10,true),(2,'supervisor',50,true)"))
            c.execute(text("insert into permissions (id,code,description) values (1,'tasks.assign','x')"))
            c.execute(text("insert into role_permissions values (2,1)"))
            c.execute(text("insert into departments (id,name,is_active) values (1,'Laser',true)"))
            c.execute(text("insert into users (id,username,password_hash,full_name,role_id,is_active,must_change_password,failed_logins) "
                           "values (10,'sup1','h','Sam Sup',2,true,false,0),(11,'wrk1','h','Wally',1,true,false,0)"))
            c.execute(text("insert into employees (user_id,department_id,workstation,phone,xp,level,streak_days) "
                           "values (10,1,'Bay 2','999',420,3,4),(11,1,'','',5,1,0)"))
        command.upgrade(cfg, "head")
        with engine.begin() as c:
            roles = {r[0] for r in c.execute(text("select name from roles"))}
            assert roles == {"employee"}                                   # supervisor row gone, worker renamed
            rows = {r[0]: r[1:] for r in c.execute(text(
                "select u.username, r.name, u.full_name, e.department_id, e.xp, e.level, e.workstation, e.availability, e.max_active_tasks "
                "from users u join roles r on r.id=u.role_id join employees e on e.user_id=u.id"))}
            assert rows["sup1"] == ("employee", "Sam Sup", 1, 420, 3, "Bay 2", "available", 5)   # identity, dept, XP kept
            assert rows["wrk1"][0] == "employee"
            assert c.execute(text("select count(*) from role_permissions")).scalar() == 0         # supervisor grants dropped
            assert c.execute(text("select count(*) from audit_logs where action='user.role_migrated'")).scalar() == 1
    finally:
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")


def test_admin_cannot_touch_owner_or_peers_or_elevate(client, H, users):
    assert client.patch(f"/users/{users['owner'].id}", headers=H["admin"], json={"full_name": "x"}).status_code == 403
    assert client.patch(f"/users/{users['admin'].id}", headers=H["admin"], json={"role": "owner"}).status_code == 403
    assert client.patch(f"/users/{users['employee'].id}", headers=H["admin"], json={"role": "owner"}).status_code == 403
    roles = {r["name"]: r for r in client.get("/roles", headers=H["owner"]).json()}
    assert client.put(f"/roles/{roles['admin']['id']}/permissions", headers=H["admin"],
                      json={"permissions": ["system.configure"]}).status_code == 403
    assert client.post("/users", headers=H["admin"], json={"username": "zz1", "password": "Passw0rd!x", "full_name": "Z",
                                                          "role": "supervisor"}).status_code == 422


# ------------------------------------------------------------------------------ preferences + availability
def test_preferences_roundtrip_and_validation(client, H):
    P = procs(client, H)
    uid, eh = employee(client, H, "rahul", title(client, H, "Fab", ["Designing", "Nesting", "Programming"]))
    body = {"primary_process_id": P["Designing"]["id"], "secondary_process_id": P["Nesting"]["id"],
            "other_process_ids": [P["Programming"]["id"]], "preferred_workstation": "Bay 3",
            "auto_assign_enabled": True, "max_active_tasks": 3}
    r = client.put(f"/users/{uid}/preferences", headers=H["admin"], json=body)
    assert r.status_code == 200, r.text
    got = client.get(f"/users/{uid}/preferences", headers=eh).json()          # employee may read their own
    assert got["primary"] == "Designing" and got["secondary"] == "Nesting" and got["other"] == ["Programming"]
    assert got["max_active_tasks"] == 3 and got["preferred_workstation"] == "Bay 3"
    assert client.put(f"/users/{uid}/preferences", headers=eh, json=body).status_code == 403   # but not edit them
    dup = {**body, "secondary_process_id": P["Designing"]["id"]}
    assert client.put(f"/users/{uid}/preferences", headers=H["admin"], json=dup).status_code == 422
    assert client.put(f"/users/{uid}/preferences", headers=H["admin"], json={**body, "primary_process_id": 99999}).status_code == 422
    assert client.put(f"/users/{uid}/preferences", headers=H["admin"], json={**body, "max_active_tasks": 0}).status_code == 422
    other, oh = employee(client, H, "other1")
    assert client.get(f"/users/{uid}/preferences", headers=oh).status_code == 403
    changed = [a for a in client.get("/audit?action=employee.preferences", headers=H["owner"]).json()]
    assert changed and changed[0]["entity_id"] == str(uid)


def test_availability_rules(client, H):
    uid, eh = employee(client, H, "avail1")
    assert client.put(f"/users/{uid}/availability", headers=eh, json={"availability": "on_break"}).status_code == 200
    assert client.get("/auth/me", headers=eh).json()["availability"] == "on_break"
    assert client.put(f"/users/{uid}/availability", headers=eh, json={"availability": "on_leave"}).status_code == 403
    assert client.put(f"/users/{uid}/availability", headers=H["admin"], json={"availability": "on_leave"}).status_code == 200
    assert client.put(f"/users/{uid}/availability", headers=H["admin"], json={"availability": "bogus"}).status_code == 422
    other, oh = employee(client, H, "avail2")
    assert client.put(f"/users/{uid}/availability", headers=oh, json={"availability": "available"}).status_code == 403


# ------------------------------------------------------------------------------ claiming
def first_task(client, H, F, name="Designing", idx=0):
    return steps_of(client, H, F["comps"][idx]["id"])[name]["id"]


def test_available_and_claim_flow(client, H):
    F = setup_factory(client, H, n_components=2, qty=5, sheets=10)
    td = title(client, H, "Designer", ["Designing"])
    d1, h1 = employee(client, H, "dz1", td)
    lz, hl = employee(client, H, "lz1", title(client, H, "Laser Op", ["Laser Cutting"]))
    avail = client.get("/tasks/available", headers=h1).json()
    assert {t["stage"] for t in avail} == {"Designing"} and len(avail) == 2        # only what they are eligible for
    assert all(t["ready"] and t["estimated_minutes"] > 0 and "priority" in t and "delivery_deadline" in t for t in avail)
    laser_view = client.get("/tasks/available", headers=hl).json()
    assert {t["stage"] for t in laser_view} == {"Laser Cutting"} and not any(t["ready"] for t in laser_view)
    tid = first_task(client, H, F)
    r = client.post(f"/tasks/{tid}/claim", headers=h1)
    assert r.status_code == 200 and r.json()["assigned_user_id"] == d1 and r.json()["status"] == "assigned"
    assert len(client.get("/tasks/available", headers=h1).json()) == 1             # it moved from "available" to "my work" for them
    assert [t["task_id"] for t in client.get("/tasks/mine", headers=h1).json()] == [tid]
    assert client.post(f"/tasks/{tid}/claim", headers=h1).status_code == 200        # v4.1: idempotent (already taking part), no longer 409
    assert client.post(f"/tasks/{tid}/claim", headers=hl).status_code == 403        # v4.1: not "taken" any more - hl simply is not eligible for Designing
    # not eligible / not ready
    t2 = first_task(client, H, F, idx=1)
    assert client.post(f"/tasks/{t2}/claim", headers=hl).status_code == 403
    laser_tid = steps_of(client, H, F["comps"][0]["id"])["Laser Cutting"]["id"]
    assert client.post(f"/tasks/{laser_tid}/claim", headers=hl).status_code == 409   # upstream not finished
    hist = client.get(f"/tasks/{tid}/history", headers=H["admin"]).json()
    assert hist[-1]["action"] == "task.claim" and hist[-1]["user_id"] == d1


def test_claim_respects_availability_and_max_active(client, H):
    F = setup_factory(client, H, n_components=3, qty=5, sheets=10)
    uid, eh = employee(client, H, "capped", title(client, H, "Designer", ["Designing"]))
    client.put(f"/users/{uid}/preferences", headers=H["admin"], json={"max_active_tasks": 1})
    client.put(f"/users/{uid}/availability", headers=eh, json={"availability": "unavailable"})
    t0, t1 = first_task(client, H, F, idx=0), first_task(client, H, F, idx=1)
    assert client.post(f"/tasks/{t0}/claim", headers=eh).status_code == 409
    client.put(f"/users/{uid}/availability", headers=eh, json={"availability": "available"})
    assert client.post(f"/tasks/{t0}/claim", headers=eh).status_code == 200
    r = client.post(f"/tasks/{t1}/claim", headers=eh)
    assert r.status_code == 409 and "maximum" in r.text


def test_claim_needs_permission(client, H):
    F = setup_factory(client, H, n_components=1, qty=5, sheets=10)
    roles = {r["name"]: r for r in client.get("/roles", headers=H["owner"]).json()}
    perms = [p for p in roles["employee"]["permissions"] if p != "tasks.claim"]
    client.put(f"/roles/{roles['employee']['id']}/permissions", headers=H["owner"], json={"permissions": perms})
    uid, eh = employee(client, H, "noclaim", title(client, H, "Designer", ["Designing"]))
    assert client.post(f"/tasks/{first_task(client, H, F)}/claim", headers=eh).status_code == 403
    assert client.get("/tasks/available", headers=eh).status_code == 403


def test_concurrent_claims_share_the_task_with_exactly_one_lead(client, H):
    """v4.1: claiming no longer locks a task. 8 simultaneous claims all succeed; exactly ONE becomes the lead (task.claim), the
    other seven JOIN (task.join); nobody is duplicated or errors even under a real race."""
    F = setup_factory(client, H, n_components=1, qty=5, sheets=10)
    td = title(client, H, "Designer", ["Designing"])
    heads = [employee(client, H, f"racer{i}", td)[1] for i in range(8)]
    tid = first_task(client, H, F)
    with ThreadPoolExecutor(8) as ex:
        codes = list(ex.map(lambda h: client.post(f"/tasks/{tid}/claim", headers=h).status_code, heads))
    assert codes == [200] * 8, codes
    with SessionLocal() as db:
        q = lambda a: db.execute(text("select count(*) from audit_logs where action=:a and entity_id=:i"), {"a": a, "i": str(tid)}).scalar()
        assert q("task.claim") == 1 and q("task.join") == 7                       # one lead, seven joiners
        assert db.execute(text("select count(*) from task_participants where component_process_id=:i"), {"i": tid}).scalar() == 8
        assert db.execute(text("select count(distinct user_id) from task_participants where component_process_id=:i"), {"i": tid}).scalar() == 8


def test_same_person_parallel_claims_cannot_exceed_max(client, H):
    F = setup_factory(client, H, n_components=4, qty=5, sheets=10)
    uid, eh = employee(client, H, "greedy", title(client, H, "Designer", ["Designing"]))
    client.put(f"/users/{uid}/preferences", headers=H["admin"], json={"max_active_tasks": 2})
    tids = [first_task(client, H, F, idx=i) for i in range(4)]
    with ThreadPoolExecutor(4) as ex:
        codes = list(ex.map(lambda t: client.post(f"/tasks/{t}/claim", headers=eh).status_code, tids))
    assert sorted(codes) == [200, 200, 409, 409], codes


# ------------------------------------------------------------------------------ assignment engine
def test_auto_assign_skips_leave_cap_and_optout(client, H):
    F = setup_factory(client, H, n_components=3, qty=5, sheets=10)
    td = title(client, H, "Designer", ["Designing"])
    a, _ = employee(client, H, "emp_a", td)
    b, _ = employee(client, H, "emp_b", td)
    c, _ = employee(client, H, "emp_c", td)
    client.put(f"/users/{a}/availability", headers=H["admin"], json={"availability": "on_leave"})
    client.put(f"/users/{b}/preferences", headers=H["admin"], json={"auto_assign_enabled": False})
    P = procs(client, H)["Designing"]["id"]
    client.put(f"/users/{c}/preferences", headers=H["admin"], json={"max_active_tasks": 2})
    res = client.post("/tasks/auto-assign", headers=H["admin"], json={"process_id": P}).json()
    assert [x["assignee_id"] for x in res["assigned"]] == [c, c]                    # only c, and only up to its cap
    assert len(res["unassignable"]) == 1 and "maximum active tasks" in res["unassignable"][0]["reason"]
    assert "on leave" in res["unassignable"][0]["reason"] and "automatic assignment is off" in res["unassignable"][0]["reason"]


def test_preference_breaks_near_ties_and_default_tasks_grant_eligibility(client, H):
    F = setup_factory(client, H, n_components=1, qty=5, sheets=10)
    assert client.patch(f"/orders/{F['order']['id']}", headers=H["admin"], json={"priority": 3}).status_code == 200  # fixture order is urgent
    P = procs(client, H)
    td = title(client, H, "Designer", ["Designing"])
    plain, _ = employee(client, H, "plain", td)
    keen, _ = employee(client, H, "keen", td)
    set_xp(plain, 0)
    set_xp(keen, 900)                                                              # XP would favour 'plain'
    client.put(f"/users/{keen}/preferences", headers=H["admin"], json={"primary_process_id": P["Designing"]["id"]})
    res = client.post("/tasks/auto-assign", headers=H["admin"], json={"process_id": P["Designing"]["id"], "dry_run": True}).json()
    assert res["assigned"][0]["assignee_id"] == keen and res["assigned"][0]["preference"] == "primary"
    # v2.2: an administrator-set DEFAULT TASK makes the employee eligible for that stage even without the job title
    outsider, oh = employee(client, H, "outsider", title(client, H, "Cutter", ["Laser Cutting"]))
    assert client.post(f"/tasks/{first_task(client, H, F)}/claim", headers=oh).status_code == 403   # not yet
    client.put(f"/users/{outsider}/preferences", headers=H["admin"], json={"primary_process_id": P["Designing"]["id"]})
    again = client.post("/tasks/auto-assign", headers=H["admin"], json={"process_id": P["Designing"]["id"], "dry_run": True}).json()
    assert again["assigned"][0]["assignee_id"] == outsider          # primary preference wins the ranking
    assert client.post(f"/tasks/{first_task(client, H, F)}/claim", headers=oh).status_code == 200


def test_urgent_tasks_ignore_preference(client, H):
    F = setup_factory(client, H, n_components=1, qty=5, sheets=10)
    P = procs(client, H)["Designing"]["id"]
    td = title(client, H, "Designer", ["Designing"])
    plain, _ = employee(client, H, "plain2", td)
    keen, _ = employee(client, H, "keen2", td)
    set_xp(plain, 0)
    set_xp(keen, 900)
    client.put(f"/users/{keen}/preferences", headers=H["admin"], json={"primary_process_id": P})
    tid = first_task(client, H, F)
    client.patch(f"/tasks/{tid}/schedule", headers=H["admin"], json={"priority": 1})
    res = client.post("/tasks/auto-assign", headers=H["admin"], json={"process_id": P, "dry_run": True}).json()
    assert res["assigned"][0]["assignee_id"] == plain


def test_workload_in_minutes_matters(client, H):
    """Same task COUNT, different estimated duration: the person with less queued work wins."""
    F = setup_factory(client, H, n_components=3, qty=5, sheets=10)
    P = procs(client, H)["Designing"]["id"]
    td = title(client, H, "Designer", ["Designing"])
    heavy, _ = employee(client, H, "heavy", td)
    light, _ = employee(client, H, "light", td)
    set_xp(heavy, 0)
    set_xp(light, 500)
    assert client.patch(f"/processes/{P}", headers=H["owner"], json={"std_minutes_per_piece": 60}).status_code == 200
    c0 = first_task(client, H, F, idx=0)
    client.post(f"/tasks/{c0}/assign", headers=H["admin"], json={"assignee_id": heavy})
    client.post(f"/tasks/{first_task(client, H, F, idx=1)}/assign", headers=H["admin"], json={"assignee_id": light})
    client.post(f"/tasks/{first_task(client, H, F, idx=1)}/progress", headers=H["admin"], json={"completed": 4})
    res = client.post("/tasks/auto-assign", headers=H["admin"], json={"process_id": P, "dry_run": True}).json()
    assert res["assigned"][0]["assignee_id"] == light                               # light has 1 piece left vs heavy's 5


# ------------------------------------------------------------------------------ cancel / reschedule / reassign / audit
def test_cancel_reschedule_reassign_audited(client, H):
    F = setup_factory(client, H, n_components=2, qty=5, sheets=10)
    td = title(client, H, "Designer", ["Designing"])
    a, ah = employee(client, H, "can_a", td)
    b, bh = employee(client, H, "can_b", td)
    t0, t1 = first_task(client, H, F, idx=0), first_task(client, H, F, idx=1)
    client.post(f"/tasks/{t0}/assign", headers=H["admin"], json={"assignee_id": a})
    assert client.post(f"/tasks/{t0}/assign", headers=H["admin"], json={"assignee_id": b}).status_code == 200   # reassign
    r = client.patch(f"/tasks/{t0}/schedule", headers=H["admin"], json={"priority": 1, "delivery_date": "2031-01-15"})
    assert r.status_code == 200 and r.json()["priority"] == 1
    assert client.patch(f"/tasks/{t0}/schedule", headers=H["admin"], json={"delivery_date": "15/01/2031"}).status_code == 422
    assert client.patch(f"/tasks/{t0}/schedule", headers=ah, json={"priority": 3}).status_code == 403
    assert client.post(f"/tasks/{t1}/cancel", headers=H["admin"], json={"reason": ""}).status_code == 422
    assert client.post(f"/tasks/{t1}/cancel", headers=bh, json={"reason": "no longer needed"}).status_code == 403
    c = client.post(f"/tasks/{t1}/cancel", headers=H["admin"], json={"reason": "customer dropped part"})
    assert c.status_code == 200 and c.json()["status"] == "cancelled"
    assert t1 not in [t["task_id"] for t in client.get("/tasks/available", headers=ah).json()]
    assert client.post(f"/tasks/{t1}/claim", headers=ah).status_code == 409
    assert client.post(f"/tasks/{t1}/cancel", headers=H["admin"], json={"reason": "again please"}).status_code == 409
    acts = [(h["action"]) for h in client.get(f"/tasks/{t0}/history", headers=H["admin"]).json()]
    assert acts == ["task.assign", "task.assign", "task.reschedule"]
    first = client.get(f"/tasks/{t0}/history", headers=H["admin"]).json()
    assert first[1]["detail"]["previous"] == a and first[1]["detail"]["assignee"] == b
    assert client.get(f"/tasks/{t1}/history", headers=H["admin"]).json()[-1]["detail"]["reason"] == "customer dropped part"
    assert client.get("/audit", headers=H["admin"]).status_code == 403             # audit history: owner only
    assert any(x["action"] == "task.cancel" for x in client.get("/audit?action=task.cancel", headers=H["owner"]).json())


def test_cancel_refused_when_production_exists(client, H):
    F = setup_factory(client, H, n_components=1, qty=5, sheets=10)
    uid, eh = employee(client, H, "prod1", title(client, H, "Designer", ["Designing"]))
    tid = first_task(client, H, F)
    client.post(f"/tasks/{tid}/assign", headers=H["admin"], json={"assignee_id": uid})
    assert client.post(f"/tasks/{tid}/progress", headers=eh, json={"completed": 2}).status_code == 200
    r = client.post(f"/tasks/{tid}/cancel", headers=H["admin"], json={"reason": "changed my mind"})
    assert r.status_code == 409 and "production recorded" in r.text


def test_admin_manages_departments(client, H):
    r = client.post("/departments", headers=H["admin"], json={"name": "Painting Shop"})
    assert r.status_code == 201
    did = r.json()["id"]
    assert client.post("/departments", headers=H["employee"], json={"name": "Nope"}).status_code == 403
    assert client.post("/departments", headers=H["admin"], json={"name": "Painting Shop"}).status_code == 409
    assert client.patch(f"/departments/{did}", headers=H["admin"], json={"name": "Paint Shop"}).json()["name"] == "Paint Shop"
    client.post("/departments", headers=H["admin"], json={"name": "Packing"})
    assert client.patch(f"/departments/{did}", headers=H["admin"], json={"name": "packing"}).status_code == 409
    assert client.patch(f"/departments/{did}", headers=H["admin"], json={"name": " "}).status_code == 422
    assert client.patch(f"/departments/{did}", headers=H["admin"], json={"is_active": "no"}).status_code == 422
    assert client.patch(f"/departments/{did}", headers=H["admin"], json={"is_active": False}).json()["is_active"] is False
    assert client.patch(f"/departments/{did}", headers=H["employee"], json={"name": "x"}).status_code == 403
    assert client.patch("/departments/99999", headers=H["admin"], json={"name": "x"}).status_code == 404
    assert any(a["action"] == "department.update" for a in client.get("/audit?action=department.update", headers=H["owner"]).json())
