"""V4.2: one task can be opened to one more department. It only ADDS access, needs a reason, is audited, and never strands work."""
from sqlalchemy import select
from app.core.db import SessionLocal
from app.models import AuditLog, Notification
from tests.test_integration import setup_factory, steps_of
from tests.test_staff import employee, procs
from tests.test_v41_departments import mk_dept, only_dept_for


def world(client, H):
    """Designing belongs to department 'Design Team' (member: dea). 'Overflow' has no link to Designing (member: ova, ovb)."""
    client.put("/settings/auto-assign", headers=H["admin"], json={"enabled": False})
    F = setup_factory(client, H, n_components=2, qty=10, sheets=10)
    P = procs(client, H)
    only_dept_for(P["Designing"]["id"])
    design = mk_dept(client, H, "Design Team", [P["Designing"]["id"]]).json()
    overflow = mk_dept(client, H, "Overflow", []).json()
    dea = employee(client, H, "dea")
    ova, ovb = employee(client, H, "ova"), employee(client, H, "ovb")
    assert client.put(f"/departments/{design['id']}/members", headers=H["admin"], json={"user_ids": [dea[0]]}).status_code == 200
    assert client.put(f"/departments/{overflow['id']}/members", headers=H["admin"], json={"user_ids": [ova[0], ovb[0]]}).status_code == 200
    t1, t2 = (steps_of(client, H, c["id"])["Designing"]["id"] for c in F["comps"])
    return dict(F=F, design=design, overflow=overflow, dea=dea, ova=ova, ovb=ovb, t1=t1, t2=t2)


def ids(client, who, path="/tasks/available"):
    return [t["task_id"] for t in client.get(path, headers=who[1]).json()]


def test_opening_one_task_adds_access_for_that_task_only(client, H):
    w = world(client, H)
    t1, t2, ova, dea = w["t1"], w["t2"], w["ova"], w["dea"]
    assert t1 in ids(client, dea) and t1 not in ids(client, ova) and t1 not in ids(client, ova, "/tasks/department")
    assert client.post(f"/tasks/{t1}/claim", headers=ova[1]).status_code == 403               # not eligible yet
    assert client.post(f"/tasks/{t1}/progress", headers=ova[1], json={"completed": 1}).status_code == 403
    r = client.put(f"/tasks/{t1}/departments", headers=H["admin"], json={"department_id": w["overflow"]["id"], "reason": "Design team is overloaded this week"})
    assert r.status_code == 200 and r.json()["added"] is True and r.json()["departments"][0]["department"] == "Overflow"
    assert t1 in ids(client, ova) and t1 in ids(client, ova, "/tasks/department") and t1 in ids(client, w["ovb"])
    assert t2 not in ids(client, ova)                                                            # the other Designing task is NOT opened
    assert t1 in ids(client, dea)                                                                # the original department keeps it too
    assert client.post(f"/tasks/{t2}/claim", headers=ova[1]).status_code == 403
    assert client.post(f"/tasks/{t1}/claim", headers=ova[1]).status_code == 200
    assert client.post(f"/tasks/{t1}/progress", headers=w["ovb"][1], json={"completed": 4}).status_code == 200     # a colleague joins by working
    assert client.post(f"/tasks/{t1}/progress", headers=dea[1], json={"completed": 3}).status_code == 200          # so does the original department
    ps = {p["name"]: p["completed"] for p in client.get(f"/tasks/{t1}/participants", headers=H["admin"]).json()}
    assert ps == {"Ova": 0, "Ovb": 4, "Dea": 3}
    row = next(t for t in client.get("/tasks/department", headers=ova[1]).json() if t["task_id"] == t1)
    assert row["extra_departments"] == ["Overflow"]


def test_reason_idempotence_closed_tasks_and_permissions(client, H):
    w = world(client, H)
    t1, o = w["t1"], w["overflow"]["id"]
    put = lambda who, body, tid=t1: client.put(f"/tasks/{tid}/departments", headers=H[who], json=body)
    assert put("admin", {"department_id": o, "reason": ""}).status_code == 422                  # a reason is required
    assert put("admin", {"department_id": 999999, "reason": "no such"}).status_code == 422
    assert put("employee", {"department_id": o, "reason": "let me in"}).status_code == 403       # floor staff cannot open tasks
    assert client.get(f"/tasks/{t1}/departments", headers=H["employee"]).status_code == 403
    assert put("admin", {"department_id": o, "reason": "overloaded"}).json()["added"] is True
    again = put("admin", {"department_id": o, "reason": "overloaded"})
    assert again.status_code == 200 and again.json()["added"] is False and len(again.json()["departments"]) == 1      # idempotent
    inactive = mk_dept(client, H, "Closed Dept").json()
    client.patch(f"/departments/{inactive['id']}", headers=H["admin"], json={"is_active": False})
    assert put("admin", {"department_id": inactive["id"], "reason": "x y z"}).status_code == 422
    assert client.put("/tasks/999999/departments", headers=H["admin"], json={"department_id": o, "reason": "abc"}).status_code == 404
    # finished work cannot be opened to another department
    assert client.post(f"/tasks/{w['t2']}/progress", headers=w["dea"][1], json={"completed": 10}).status_code == 200
    assert client.post(f"/tasks/{w['t2']}/complete", headers=w["dea"][1]).status_code == 200
    assert put("admin", {"department_id": o, "reason": "too late"}, w["t2"]).status_code == 409


def test_removing_access_keeps_participants_and_their_work(client, H):
    w = world(client, H)
    t1, o, ova, ovb = w["t1"], w["overflow"]["id"], w["ova"], w["ovb"]
    client.put(f"/tasks/{t1}/departments", headers=H["admin"], json={"department_id": o, "reason": "overloaded"})
    assert client.post(f"/tasks/{t1}/progress", headers=ova[1], json={"completed": 5}).status_code == 200
    assert client.delete(f"/tasks/{t1}/departments/{o}", headers=H["admin"]).status_code == 422                 # reason required to remove too
    r = client.delete(f"/tasks/{t1}/departments/{o}", params={"reason": "design team is back"}, headers=H["admin"])
    assert r.status_code == 200 and r.json()["departments"] == []
    assert client.delete(f"/tasks/{t1}/departments/{o}", params={"reason": "again"}, headers=H["admin"]).status_code == 404
    assert t1 not in ids(client, ovb) and t1 not in ids(client, ovb, "/tasks/department")                       # someone who never took part loses it
    assert client.post(f"/tasks/{t1}/progress", headers=ovb[1], json={"completed": 1}).status_code == 403
    assert t1 in [t["task_id"] for t in client.get("/tasks/mine", headers=ova[1]).json()]                         # a participant keeps working
    assert client.post(f"/tasks/{t1}/progress", headers=ova[1], json={"completed": 2}).status_code == 200
    lg = client.get(f"/tasks/{t1}/logs", headers=H["admin"]).json()
    assert [(x["employee"], x["completed"]) for x in lg] == [("Ova", 5), ("Ova", 2)]                              # history untouched
    client.put(f"/tasks/{t1}/departments", headers=H["admin"], json={"department_id": o, "reason": "needed again"})  # can be re-opened
    assert t1 in ids(client, ovb)
    with SessionLocal() as s:
        acts = [a.action for a in s.scalars(select(AuditLog).where(AuditLog.entity == "component_process", AuditLog.entity_id == str(t1)))
                if a.action.startswith("tasks.department_access")]
        assert acts == ["tasks.department_access_add", "tasks.department_access_remove", "tasks.department_access_add"]
        note = s.scalars(select(Notification).where(Notification.kind == "task_department_access")).all()
        assert {n.user_id for n in note} >= {ova[0], ovb[0]}                                                      # the department was told


def test_a_lead_of_the_added_department_may_manage_that_task(client, H):
    """A custom role below admin rank that may assign tasks is limited to its own department's processes - until a task is opened to it."""
    w = world(client, H)
    t1, o = w["t1"], w["overflow"]["id"]
    r = client.post("/roles", headers=H["owner"], json={"name": "shiftlead", "rank": 50, "permissions": [
        "orders.read", "production.update_own", "production.update_any", "tasks.assign", "tasks.claim"]})
    assert r.status_code == 201, r.text
    lead = employee(client, H, "ovlead", role="shiftlead")
    client.put(f"/departments/{o}/members", headers=H["admin"], json={"user_ids": [w["ova"][0], w["ovb"][0], lead[0]]})
    assert client.post(f"/tasks/{t1}/assign", headers=lead[1], json={"user_id": w["ova"][0]}).status_code == 403          # outside its scope today
    client.put(f"/tasks/{t1}/departments", headers=H["admin"], json={"department_id": o, "reason": "overloaded"})
    r = client.post(f"/tasks/{t1}/assign", headers=lead[1], json={"user_id": w["ova"][0]})
    assert r.status_code == 200, r.text
    assert client.post(f"/tasks/{w['t2']}/assign", headers=lead[1], json={"user_id": w["ova"][0]}).status_code == 403    # only THAT task
