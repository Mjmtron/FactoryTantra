"""v4.1 department management: description, members, workflow (process) mapping, safe deletion with open work."""
from sqlalchemy import delete, select, text
from app.core.db import SessionLocal
from app.models import AuditLog, DepartmentProcess
from tests.test_integration import setup_factory, steps_of
from tests.test_staff import employee, procs, title


def mk_dept(client, H, name, process_ids=(), description="", who="admin"):
    r = client.post("/departments", headers=H[who], json={"name": name, "description": description, "process_ids": list(process_ids)})
    return r


def only_dept_for(process_id):
    """Test isolation: make the department we create the ONLY one handling this process."""
    with SessionLocal() as s:
        s.execute(delete(DepartmentProcess).where(DepartmentProcess.process_id == process_id))
        s.commit()


def test_create_edit_describe_and_permissions(client, H):
    P = procs(client, H)
    r = mk_dept(client, H, "Finishing Bay", [P["Designing"]["id"]], "Buffing and polishing")
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["description"] == "Buffing and polishing" and [p["name"] for p in d["processes"]] == ["Designing"] and d["member_count"] == 0
    assert mk_dept(client, H, "finishing bay").status_code == 409                       # names are unique, case-insensitively
    assert mk_dept(client, H, "x", [999999]).status_code == 422                          # unknown process
    assert mk_dept(client, H, "Too Long", description="x" * 501).status_code == 422
    assert mk_dept(client, H, "Nope", who="employee").status_code == 403                 # employees cannot manage departments
    r = client.patch(f"/departments/{d['id']}", headers=H["admin"], json={"name": "Finishing", "description": "Buffing, polishing, cleaning"})
    assert r.status_code == 200 and r.json()["name"] == "Finishing" and r.json()["description"] == "Buffing, polishing, cleaning"
    assert client.patch(f"/departments/{d['id']}", headers=H["admin"], json={"is_active": "no"}).status_code == 422
    assert client.patch(f"/departments/{d['id']}", headers=H["employee"], json={"name": "Hacked"}).status_code == 403
    listing = {x["id"]: x for x in client.get("/departments", headers=H["employee"]).json()}                 # visible to everyone who is logged in
    assert listing[d["id"]]["name"] == "Finishing"
    with SessionLocal() as s:
        acts = {a.action for a in s.scalars(select(AuditLog).where(AuditLog.entity == "department", AuditLog.entity_id == str(d["id"])))}
    assert {"department.create", "department.update"} <= acts


def test_members_move_and_detach_without_touching_history(client, H):
    a = mk_dept(client, H, "Dept A").json(); b = mk_dept(client, H, "Dept B").json()
    uid, _ = employee(client, H, "movey")
    r = client.put(f"/departments/{a['id']}/members", headers=H["admin"], json={"user_ids": [uid]})
    assert r.status_code == 200 and [m["user_id"] for m in r.json()["members"]] == [uid]
    r = client.put(f"/departments/{b['id']}/members", headers=H["admin"], json={"user_ids": [uid]})          # moving = membership changes
    assert r.json()["moved"] == 1
    assert client.get(f"/departments/{a['id']}", headers=H["admin"]).json()["members"] == []
    assert client.get(f"/departments/{b['id']}", headers=H["admin"]).json()["member_count"] == 1
    assert client.put(f"/departments/{b['id']}/members", headers=H["admin"], json={"user_ids": []}).status_code == 422
    assert client.put(f"/departments/{b['id']}/members", headers=H["employee"], json={"user_ids": [uid]}).status_code == 403
    assert client.delete(f"/departments/{a['id']}/members/{uid}", headers=H["admin"]).status_code == 404       # not in A any more
    assert client.delete(f"/departments/{b['id']}/members/{uid}", headers=H["admin"]).json()["members"] == []


def test_process_mapping_makes_members_eligible_for_the_work(client, H):
    F = setup_factory(client, H, n_components=1, qty=5, sheets=10)
    P = procs(client, H); pid = P["Designing"]["id"]
    only_dept_for(pid)
    d = mk_dept(client, H, "CAD Team").json()
    uid, h = employee(client, H, "cadguy")
    client.put("/settings/auto-assign", headers=H["admin"], json={"enabled": False})
    tid = steps_of(client, H, F["comps"][0]["id"])["Designing"]["id"]
    client.put(f"/departments/{d['id']}/members", headers=H["admin"], json={"user_ids": [uid]})
    assert client.post(f"/tasks/{tid}/claim", headers=h).status_code == 403              # in a department that does not handle Designing
    r = client.put(f"/departments/{d['id']}/processes", headers=H["admin"], json={"process_ids": [pid]})
    assert r.status_code == 200 and [p["name"] for p in r.json()["processes"]] == ["Designing"]
    assert client.post(f"/tasks/{tid}/claim", headers=h).status_code == 200              # now the department's work is theirs
    assert client.put(f"/departments/{d['id']}/processes", headers=H["admin"], json={"process_ids": "x"}).status_code == 422
    assert client.put(f"/departments/{d['id']}/processes", headers=H["admin"], json={"process_ids": [987654]}).status_code == 422


def test_cannot_delete_a_department_that_carries_open_work_unless_reassigned(client, H):
    F = setup_factory(client, H, n_components=1, qty=5, sheets=10)
    P = procs(client, H); pid = P["Designing"]["id"]
    only_dept_for(pid)
    old = mk_dept(client, H, "Old CAD", [pid]).json(); new = mk_dept(client, H, "New CAD").json()
    uid, h = employee(client, H, "caddy")
    client.put(f"/departments/{old['id']}/members", headers=H["admin"], json={"user_ids": [uid]})
    det = client.get(f"/departments/{old['id']}", headers=H["admin"]).json()
    assert det["active_tasks"] >= 1 and det["delete_blockers"]["active_tasks"] >= 1 and det["delete_blockers"]["employees"] == 1
    r = client.delete(f"/departments/{old['id']}", headers=H["admin"])
    assert r.status_code == 409 and r.json()["detail"]["code"] == "department_has_active_work"
    assert client.get(f"/departments/{old['id']}", headers=H["admin"]).status_code == 200                      # nothing was deleted or detached
    assert client.get(f"/departments/{old['id']}", headers=H["admin"]).json()["member_count"] == 1
    assert client.delete(f"/departments/{old['id']}", headers=H["admin"], params={"reassign_to": old["id"]}).status_code == 422
    assert client.delete(f"/departments/{old['id']}", headers=H["admin"], params={"reassign_to": 987654}).status_code == 422
    client.patch(f"/departments/{new['id']}", headers=H["admin"], json={"is_active": False})
    assert client.delete(f"/departments/{old['id']}", headers=H["admin"], params={"reassign_to": new["id"]}).status_code == 422   # target must be active
    client.patch(f"/departments/{new['id']}", headers=H["admin"], json={"is_active": True})
    r = client.delete(f"/departments/{old['id']}", headers=H["admin"], params={"reassign_to": new["id"]})
    assert r.status_code == 200 and r.json()["deleted"] and r.json()["reassigned"]["employees_moved"] == 1 and r.json()["reassigned"]["processes_moved"] == 1
    nd = client.get(f"/departments/{new['id']}", headers=H["admin"]).json()
    assert [m["user_id"] for m in nd["members"]] == [uid] and [p["name"] for p in nd["processes"]] == ["Designing"]
    client.put("/settings/auto-assign", headers=H["admin"], json={"enabled": False})
    tid = steps_of(client, H, F["comps"][0]["id"])["Designing"]["id"]
    assert client.post(f"/tasks/{tid}/claim", headers=h).status_code == 200                                     # the work is still reachable


def test_empty_department_deletes_and_deactivation_warns(client, H):
    F = setup_factory(client, H, n_components=1, qty=5, sheets=10)
    pid = procs(client, H)["Designing"]["id"]
    only_dept_for(pid)
    keep = mk_dept(client, H, "Keep CAD", [pid]).json()
    r = client.patch(f"/departments/{keep['id']}", headers=H["admin"], json={"is_active": False})
    assert r.status_code == 200 and "open task" in r.json()["warning"] and r.json()["is_active"] is False   # allowed, but you are told
    gone = mk_dept(client, H, "Temp").json()
    r = client.delete(f"/departments/{gone['id']}", headers=H["admin"])
    assert r.status_code == 200 and r.json()["deleted"] is True
    assert gone["id"] not in [d["id"] for d in client.get("/departments", headers=H["admin"]).json()]
