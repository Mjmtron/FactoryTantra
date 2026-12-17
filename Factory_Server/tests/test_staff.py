"""Employee management, job titles, bonus XP, automatic assignment, Excel bulk update, account recovery."""
import io
from datetime import date, timedelta
import pytest
from openpyxl import Workbook, load_workbook
from sqlalchemy import select
from app.core.db import SessionLocal
from tests.conftest import login, make_user
from tests.test_integration import setup_factory, steps_of
import pytest as _pytest_legacy
pytestmark = _pytest_legacy.mark.usefixtures("legacy_xp")   # verifies per-piece XP numbers


def procs(client, H):
    return {p["name"]: p for p in client.get("/processes", headers=H["owner"]).json()}


def title(client, H, name, stages):
    P = procs(client, H)
    r = client.post("/job-titles", headers=H["admin"], json={"name": name, "process_ids": [P[s]["id"] for s in stages]})
    assert r.status_code == 201, r.text
    return r.json()


def employee(client, H, username, jt=None, role="employee"):
    r = client.post("/users", headers=H["admin"], json={"username": username, "password": "Passw0rd!x", "full_name": username.title(),
                                                       "role": role, **({"job_title_id": jt["id"]} if jt else {})})
    assert r.status_code == 201, r.text
    return r.json()["id"], login(client, username)


def employee_no_login(client, H, username, role="employee"):
    r = client.post("/users", headers=H["admin"], json={"username": username, "password": "Passw0rd!x", "full_name": username.title(), "role": role})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def set_xp(uid, xp):
    from app.models import Employee
    with SessionLocal() as db:
        e = db.scalar(select(Employee).where(Employee.user_id == uid))
        e.xp = xp
        db.commit()


# ------------------------------------------------------------------------------ job titles
def test_job_titles_crud_and_links(client, H):
    t = title(client, H, "Designer", ["Designing", "Nesting"])
    assert t["processes"] == ["Designing", "Nesting"] and t["employees"] == 0
    assert client.post("/job-titles", headers=H["admin"], json={"name": "designer"}).status_code == 409
    assert client.post("/job-titles", headers=H["employee"], json={"name": "X1"}).status_code == 403
    r = client.patch(f"/job-titles/{t['id']}", headers=H["admin"], json={"name": "Senior Designer", "process_ids": []})
    assert r.json()["name"] == "Senior Designer" and r.json()["processes"] == []
    assert client.get("/job-titles", headers=H["employee"]).status_code == 200      # everyone may read the list
    uid, _ = employee(client, H, "dee", t)
    assert client.delete(f"/job-titles/{t['id']}", headers=H["admin"]).status_code == 409   # still held
    client.patch(f"/users/{uid}", headers=H["admin"], json={"job_title_id": None})
    assert client.delete(f"/job-titles/{t['id']}", headers=H["admin"]).status_code == 204


# ------------------------------------------------------------------------------ employee management
def test_admin_edits_name_username_title_password(client, H, users):
    t = title(client, H, "Welder", [])
    uid, wh = employee(client, H, "walter")
    r = client.patch(f"/users/{uid}", headers=H["admin"], json={"full_name": "Walter White", "username": "wwhite", "job_title_id": t["id"]})
    assert r.status_code == 200 and r.json()["full_name"] == "Walter White" and r.json()["username"] == "wwhite"
    assert r.json()["job_title"] == "Welder"
    assert client.patch(f"/users/{uid}", headers=H["admin"], json={"username": "employee"}).status_code == 409   # taken
    assert client.patch(f"/users/{uid}", headers=H["admin"], json={"username": "a b"}).status_code == 422
    # password reset by admin ends old sessions, new login works and forces a change
    assert client.patch(f"/users/{uid}", headers=H["admin"], json={"password": "Fresh#Pass99"}).status_code == 200
    assert client.get("/auth/me", headers=wh).status_code == 401
    r = client.post("/auth/login", json={"username": "wwhite", "password": "Fresh#Pass99"})
    assert r.status_code == 200 and r.json()["must_change_password"] is True
    assert client.post("/auth/login", json={"username": "walter", "password": "Fresh#Pass99"}).status_code == 401  # old name gone


def test_admin_cannot_touch_owner_but_owner_can_edit_admin(client, H, users):
    assert client.patch(f"/users/{users['owner'].id}", headers=H["admin"], json={"full_name": "Hacked"}).status_code == 403
    r = client.patch(f"/users/{users['admin'].id}", headers=H["owner"], json={"full_name": "Anita A", "username": "anita"})
    assert r.status_code == 200 and r.json()["username"] == "anita"


def test_everyone_can_edit_own_name_username_and_phone(client, H, users):
    r = client.patch("/auth/me", headers=H["admin"], json={"full_name": "Admin Renamed", "phone": "99999"})
    assert r.status_code == 200 and r.json()["full_name"] == "Admin Renamed"
    assert client.patch("/auth/me", headers=H["employee"], json={"full_name": ""}).status_code == 422
    # own username: unique and well-formed; works for administrators too (who cannot edit themselves through /users)
    assert client.patch("/auth/me", headers=H["admin"], json={"username": "employee"}).status_code == 409
    assert client.patch("/auth/me", headers=H["admin"], json={"username": "bad name"}).status_code == 422
    r = client.patch("/auth/me", headers=H["admin"], json={"username": "anita.admin"})
    assert r.status_code == 200 and r.json()["username"] == "anita.admin"
    assert client.post("/auth/login", json={"username": "anita.admin", "password": "Passw0rd!x"}).status_code == 200
    assert client.post("/auth/login", json={"username": "admin", "password": "Passw0rd!x"}).status_code == 401
    # a worker may rename themselves but this does not give them any extra rights
    assert client.patch("/auth/me", headers=H["employee"], json={"username": "wally"}).status_code == 200
    assert client.get("/users", headers=H["employee"]).status_code == 403


def test_remove_employee_delete_vs_deactivate(client, H, users):
    mistake = employee_no_login(client, H, "typo_account")           # never signed in -> can be deleted
    assert client.delete(f"/users/{mistake}", headers=H["employee"]).status_code == 403
    assert client.delete(f"/users/{mistake}", headers=H["admin"]).status_code == 204
    assert client.get("/users", headers=H["admin"]).json() and all(u["username"] != "typo_account" for u in client.get("/users", headers=H["admin"]).json())
    # an account that has signed in has history (audit) -> deletion refused, deactivation offered
    r = client.delete(f"/users/{users['employee'].id}", headers=H["admin"])
    assert r.status_code == 409 and "Deactivate" in r.json()["detail"]
    assert client.delete(f"/users/{users['admin'].id}", headers=H["admin"]).status_code == 409   # self
    r = client.post(f"/users/{users['employee'].id}/deactivate", headers=H["admin"])                # admin may deactivate now
    assert r.status_code == 200 and r.json()["is_active"] is False


def test_deactivating_releases_open_tasks_and_auto_reassigns_when_on(client, H):
    F = setup_factory(client, H, n_components=2, qty=5, sheets=20)
    t = title(client, H, "Designer", ["Designing"])
    a, ah = employee(client, H, "dsg_a", t)
    b, bh = employee(client, H, "dsg_b", t)
    st = [steps_of(client, H, c["id"])["Designing"] for c in F["comps"]]
    for s in st:
        assert client.post(f"/tasks/{s['id']}/assign", headers=H["admin"], json={"assignee_id": a}).status_code == 200
    assert client.put("/settings/auto-assign", headers=H["admin"], json={"enabled": True}).status_code == 200
    client.post(f"/users/{a}/deactivate", headers=H["admin"])
    after = [steps_of(client, H, c["id"])["Designing"] for c in F["comps"]]
    assert all(s["assigned_user_id"] == b for s in after)                      # handed to the other designer
    assert any(n["kind"] == "tasks_released" for n in client.get("/notifications", headers=H["admin"]).json())
    # with auto-assign OFF the tasks simply return to the pool
    client.put("/settings/auto-assign", headers=H["admin"], json={"enabled": False})
    client.post(f"/users/{b}/deactivate", headers=H["admin"])
    assert all(steps_of(client, H, c["id"])["Designing"]["assigned_user_id"] is None for c in F["comps"])


# ------------------------------------------------------------------------------ bonus XP
def test_award_bonus_xp(client, H, users):
    uid, wh = employee(client, H, "star")
    before = client.get("/auth/me", headers=wh).json()
    r = client.post(f"/users/{uid}/award-xp", headers=H["admin"], json={"xp": 250, "reason": "Stayed late to finish urgent order"})
    assert r.status_code == 200 and r.json()["xp"] == before["xp"] + 250 and r.json()["level"] >= 2
    n = client.get("/notifications", headers=wh).json()
    assert any(x["kind"] == "bonus_xp" and "Stayed late" in x["body"] for x in n)
    hist = client.get(f"/users/{uid}/xp-awards", headers=H["admin"]).json()
    assert hist[0]["xp"] == 250 and hist[0]["awarded_by"] == users["admin"].id
    for bad in ({"xp": 0, "reason": "abc"}, {"xp": 10001, "reason": "abc"}, {"xp": 5, "reason": "x"}):
        assert client.post(f"/users/{uid}/award-xp", headers=H["admin"], json=bad).status_code == 422
    assert client.post(f"/users/{uid}/award-xp", headers=H["employee"], json={"xp": 5, "reason": "gift"}).status_code == 403
    lb = client.get("/leaderboard?period=week", headers=H["employee"]).json()
    assert lb[0]["name"] == "Star" and lb[0]["xp"] == 250 and lb[0]["bonus_xp"] == 250
    from sqlalchemy import text
    from app.core.db import engine
    with engine.connect() as c, pytest.raises(Exception, match="append-only"):
        c.execute(text("DELETE FROM xp_awards"))


# ------------------------------------------------------------------------------ automatic assignment
def test_auto_assign_balances_load_and_prefers_lower_xp(client, H):
    F = setup_factory(client, H, n_components=4, qty=5, sheets=20)
    t = title(client, H, "Designer", ["Designing"])
    a, _ = employee(client, H, "dsg_hi", t)
    b, _ = employee(client, H, "dsg_lo", t)
    set_xp(a, 500)                                              # the stronger player
    set_xp(b, 10)
    wl = client.get("/employees/workload?process_id=" + str(procs(client, H)["Designing"]["id"]), headers=H["admin"]).json()
    assert [w["user_id"] for w in wl] == [b, a]                  # lower XP is offered first when equally free
    dry = client.post("/tasks/auto-assign", headers=H["admin"], json={"process_id": procs(client, H)["Designing"]["id"], "dry_run": True}).json()
    assert [x["assignee_id"] for x in dry["assigned"]] == [b, a, b, a]
    assert all(steps_of(client, H, c["id"])["Designing"]["assigned_user_id"] is None for c in F["comps"])   # dry run changed nothing
    res = client.post("/tasks/auto-assign", headers=H["admin"], json={"process_id": procs(client, H)["Designing"]["id"]}).json()
    got = [steps_of(client, H, c["id"])["Designing"]["assigned_user_id"] for c in F["comps"]]
    assert sorted(got) == sorted([a, a, b, b]) and len(res["assigned"]) == 4
    assert client.post("/tasks/auto-assign", headers=H["admin"], json={"process_id": procs(client, H)["Designing"]["id"]}).json()["assigned"] == []  # idempotent


def test_availability_beats_xp(client, H):
    F = setup_factory(client, H, n_components=3, qty=5, sheets=20)
    t = title(client, H, "Designer", ["Designing"])
    busy, _ = employee(client, H, "busy_low", t)
    free, _ = employee(client, H, "free_high", t)
    set_xp(busy, 0)
    set_xp(free, 900)
    first = steps_of(client, H, F["comps"][0]["id"])["Designing"]
    client.post(f"/tasks/{first['id']}/assign", headers=H["admin"], json={"assignee_id": busy})   # busy already has 1 open task
    P = procs(client, H)["Designing"]["id"]
    res = client.post("/tasks/auto-assign", headers=H["admin"], json={"process_id": P}).json()
    # free (0 open tasks) gets the next one although it has far more XP; then they are level so lower XP (busy) is next
    assert [x["assignee_id"] for x in res["assigned"]] == [free, busy]


def test_unmapped_stage_inactive_and_permissions(client, H):
    F = setup_factory(client, H, n_components=1, qty=5, sheets=10)
    t = title(client, H, "Designer", ["Designing"])
    a, _ = employee(client, H, "only_dsg", t)
    res = client.post("/tasks/auto-assign", headers=H["admin"], json={}).json()
    assert {x["stage"] for x in res["assigned"]} == {"Designing"}
    stages_left = {x["stage"] for x in res["unassignable"]}
    assert "Laser Cutting" in stages_left and "Designing" not in stages_left
    assert "link a job title" in res["unassignable"][0]["reason"]
    client.post(f"/users/{a}/deactivate", headers=H["admin"])
    again = client.post("/tasks/auto-assign", headers=H["admin"], json={"dry_run": True}).json()
    assert any(x["stage"] == "Designing" for x in again["unassignable"])     # deactivated people are never chosen
    assert client.post("/tasks/auto-assign", headers=H["employee"], json={}).status_code == 403
    assert client.put("/settings/auto-assign", headers=H["employee"], json={"enabled": True}).status_code == 403
    assert client.get("/settings/auto-assign", headers=H["admin"]).json() == {"enabled": False}


def test_department_fallback_when_no_job_title_link(client, H):
    F = setup_factory(client, H, n_components=1, qty=5, sheets=10)
    d = client.post("/departments", headers=H["owner"], json={"name": "Design Dept"}).json()
    P = procs(client, H)["Designing"]
    client.patch(f"/processes/{P['id']}", headers=H["owner"], json={"department_ids": [d["id"]]})
    uid = client.post("/users", headers=H["admin"], json={"username": "deptguy", "password": "Passw0rd!x", "full_name": "D", "role": "employee",
                                                         "department_id": d["id"]}).json()["id"]
    res = client.post("/tasks/auto-assign", headers=H["admin"], json={"process_id": P["id"]}).json()
    assert res["assigned"][0]["assignee_id"] == uid


def test_new_components_are_auto_assigned_when_setting_is_on_and_manual_override_wins(client, H):
    F = setup_factory(client, H, n_components=0, qty=5, sheets=10)
    t = title(client, H, "Designer", ["Designing"])
    a, _ = employee(client, H, "dsg_1", t)
    b, _ = employee(client, H, "dsg_2", t)
    client.put("/settings/auto-assign", headers=H["owner"], json={"enabled": True})
    ids = []
    for i in range(4):
        r = client.post(f"/suborders/{F['sub']['id']}/components", headers=H["owner"], json={"name": f"P{i}", "required_qty": 3})
        s = next(x for x in r.json()["steps"] if x["process"] == "Designing")
        ids.append(s)
        assert s["assigned_user_id"] in (a, b) and s["status"] == "assigned"
    assert sorted(x["assigned_user_id"] for x in ids) == sorted([a, a, b, b])
    # admin moves one task manually to the other designer; progress/assignment rules still apply
    target = ids[0]
    other = b if target["assigned_user_id"] == a else a
    r = client.post(f"/tasks/{target['id']}/assign", headers=H["admin"], json={"assignee_id": other})
    assert r.status_code == 200 and r.json()["assigned_user_id"] == other
    # auto assign never steals an already-assigned task
    assert client.post("/tasks/auto-assign", headers=H["admin"], json={}).json()["assigned"] == []   # nothing unassigned is left
    mine = client.get(f"/tasks?assigned_user_id={other}", headers=H["admin"]).json()
    assert target["id"] in [t["task_id"] for t in mine]        # the manual move was persisted and survives auto-assign


# ------------------------------------------------------------------------------ excel bulk update
HDR = ["component_id", "order_number", "company", "suborder_number", "component_name", "quantity", "drawing_number", "material",
       "thickness_mm", "length_mm", "width_mm", "delivery_date", "priority", "order_expected_delivery", "order_priority"]


def sheet(rows):
    wb = Workbook(); ws = wb.active
    for r in rows:
        ws.append(r)
    b = io.BytesIO(); wb.save(b)
    return b.getvalue()


def upd(client, h, data, name="u.xlsx", **form):
    return client.post("/import/orders/update", headers=h, files={"file": (name, data)}, data=form)


def test_export_roundtrip_edit_and_apply(client, H):
    F = setup_factory(client, H, n_components=3, qty=10, sheets=30)
    x = client.get(f"/import/export?order_id={F['order']['id']}", headers=H["admin"])
    ws = load_workbook(io.BytesIO(x.content)).active
    rows = list(ws.iter_rows(values_only=True))
    assert list(rows[0]) == HDR + ["bending", "pdf_name"] and len(rows) == 4   # v3.1 appends bending, V4.2 pdf_name and rows[1][1] == "1001"
    new_due = str(date.today() + timedelta(days=45))
    edited = [rows[0]] + [list(r) for r in rows[1:]]
    edited[1][5] = 25                                   # quantity of component 1
    edited[2][11] = new_due                              # delivery date component 2
    edited[3][4] = None                                  # blank name cell -> unchanged
    edited[1][13] = new_due                              # order level date
    data = sheet(edited)
    dry = upd(client, H["admin"], data, dry_run="true").json()
    assert dry["ok"] and dry["summary"]["components_updated"] == 2 and dry["summary"]["orders_updated"] == 1
    assert client.get(f"/components/{F['comps'][0]['id']}", headers=H["admin"]).json()["required_qty"] == 10      # dry run = nothing saved
    r = upd(client, H["admin"], data)
    assert r.status_code == 200 and r.json()["summary"]["components_unchanged"] == 1
    c1 = client.get(f"/components/{F['comps'][0]['id']}", headers=H["admin"]).json()
    assert c1["required_qty"] == 25 and all(s["required_qty"] == 25 for s in c1["steps"])
    assert client.get(f"/components/{F['comps'][1]['id']}", headers=H["admin"]).json()["delivery_date"] == new_due
    assert client.get(f"/components/{F['comps'][2]['id']}", headers=H["admin"]).json()["name"] == "Bracket 3"   # blank = unchanged
    assert client.get(f"/orders/{F['order']['id']}", headers=H["admin"]).json()["expected_delivery"] == new_due
    assert any(n["kind"] == "delivery_changed" for n in client.get("/notifications", headers=H["owner"]).json())


def test_bulk_update_adds_components_and_suborders_matching_by_drawing(client, H):
    F = setup_factory(client, H, n_components=2, qty=10, sheets=30)
    data = sheet([HDR[1:],
                  ["1001", None, "1001-A", None, 12, "DWG-001", None, None, None, None, None, None, None, None],      # match by drawing number
                  ["1001", "Company X", "1001-A", "Brand New Part", 7, "DWG-NEW", "SS304", 3, 400, 200, None, None, None, None],
                  ["1001", None, "1001-C", "Part in new suborder", 4, None, None, None, None, None, None, None, None, None]])
    r = upd(client, H["admin"], data)
    assert r.status_code == 200, r.text
    assert r.json()["summary"]["components_created"] == 2 and r.json()["summary"]["components_updated"] == 1
    comps = client.get(f"/components?order_id={F['order']['id']}", headers=H["admin"]).json()
    assert len(comps) == 4 and {c["name"] for c in comps} >= {"Brand New Part", "Part in new suborder"}
    new = next(c for c in comps if c["name"] == "Brand New Part")
    assert len(client.get(f"/components/{new['id']}", headers=H["admin"]).json()["steps"]) == 7          # default workflow
    subs = [s["suborder_number"] for s in client.get(f"/orders/{F['order']['id']}", headers=H["admin"]).json()["suborders"]]
    assert "1001-C" in subs


def test_bulk_update_validation_all_or_nothing(client, H):
    F = setup_factory(client, H, n_components=2, qty=10, sheets=30)
    uid, wh = employee(client, H, "dsg")
    sid = steps_of(client, H, F["comps"][0]["id"])["Designing"]["id"]
    client.post(f"/tasks/{sid}/assign", headers=H["admin"], json={"assignee_id": uid})
    client.post(f"/tasks/{sid}/progress", headers=wh, json={"completed": 6})
    cid = F["comps"][0]["id"]; cid2 = F["comps"][1]["id"]
    data = sheet([HDR,
                  [cid, "1001", None, "1001-A", None, 4, None, None, None, None, None, None, None, None, None],       # below the 6 already made
                  [cid2, "1001", "Wrong Co", "1001-A", None, 11, None, None, None, None, None, None, None, None, None],  # wrong company
                  [None, "9999", None, "1001-A", "x", 1, None, None, None, None, None, None, None, None, None],          # unknown order
                  [cid2, "1001", None, "1001-A", None, 11, None, "Unobtainium", None, None, None, "31/12/2026", 9, None, None],
                  [cid2, "1001", None, "1001-A", None, 12, None, None, None, None, None, None, None, None, None],        # valid ...
                  [cid2, "1001", None, "1001-A", None, 13, None, None, None, None, None, None, None, None, None],        # ... and the same component twice
                  [999999, "1001", None, "1001-A", None, 5, None, None, None, None, None, None, None, None, None]])      # id from elsewhere
    r = upd(client, H["admin"], data)
    assert r.status_code == 422
    msgs = " | ".join(e["error"] for e in r.json()["errors"])
    for frag in ("cannot be below 6", "belongs to company", "does not exist", "unknown material", "YYYY-MM-DD", "priority", "twice", "does not belong"):
        assert frag in msgs, (frag, msgs)
    assert client.get(f"/components/{cid2}", headers=H["admin"]).json()["required_qty"] == 10      # nothing was saved


def test_bulk_update_csv_permissions_and_file_types(client, H):
    F = setup_factory(client, H, n_components=1, qty=10, sheets=10)
    csv = f"order_number,suborder_number,drawing_number,quantity\n1001,1001-A,DWG-001,15\n".encode()
    assert upd(client, H["employee"], csv, "x.csv").status_code == 403
    assert upd(client, H["admin"], b"MZ", "x.exe").status_code == 415
    assert upd(client, H["admin"], csv, "x.csv").status_code == 200
    assert client.get(f"/components/{F['comps'][0]['id']}", headers=H["admin"]).json()["required_qty"] == 15
    assert client.get("/import/export", headers=H["employee"]).status_code == 403


# ------------------------------------------------------------------------------ account recovery + permission upgrade
def test_reset_account_script(client, users):
    from scripts.reset_account import list_accounts, update_account
    out = update_account("owner", new_username="boss", full_name="New Boss", password="Brand#New1234")
    assert "username -> boss" in out and "password changed" in out
    assert client.post("/auth/login", json={"username": "owner", "password": "Brand#New1234"}).status_code == 401
    r = client.post("/auth/login", json={"username": "boss", "password": "Brand#New1234"})
    assert r.status_code == 200 and r.json()["must_change_password"] is True
    assert any(a["username"] == "boss" and a["role"] == "owner" and a["full_name"] == "New Boss" for a in list_accounts())
    with pytest.raises(SystemExit):
        update_account("boss", new_username="admin")            # taken
    with pytest.raises(SystemExit):
        update_account("ghost", full_name="x")
    with pytest.raises(SystemExit):
        update_account("boss")                                   # nothing to change


def test_new_permissions_reach_owner_and_existing_admin_roles(client, users):
    from app.models import AppSetting, Role
    from app.services.bootstrap import seed_defaults
    with SessionLocal() as db:
        owner = db.scalar(select(Role).where(Role.name == "owner"))
        admin = db.scalar(select(Role).where(Role.name == "admin"))
        owner.permissions = owner.permissions[:3]                                    # simulate an old installation
        admin.permissions = [p for p in admin.permissions if p.code not in ("employees.award", "tasks.auto_assign", "users.delete")]
        db.delete(db.get(AppSetting, "grants_v3"))
        db.commit()
        seed_defaults(db)
        db.commit()
        db.refresh(owner); db.refresh(admin)
        assert len(owner.permissions) == len({p.code for p in owner.permissions}) > 20
        codes = {p.code for p in admin.permissions}
        assert {"employees.award", "tasks.auto_assign", "users.delete", "users.deactivate", "jobtitles.write"} <= codes
        # an owner customisation made AFTER the upgrade is never overwritten
        admin.permissions = [p for p in admin.permissions if p.code != "employees.award"]
        db.commit()
        seed_defaults(db)
        db.commit()
        db.refresh(admin)
        assert "employees.award" not in {p.code for p in admin.permissions}


# ------------------------------------------------------------------------------ worker profile page data
def test_worker_profile_has_rich_information(client, H, users):
    F = setup_factory(client, H, n_components=2, qty=10, sheets=20)
    t = title(client, H, "Designer", ["Designing"])
    uid, wh = employee(client, H, "pro", t)
    s1 = steps_of(client, H, F["comps"][0]["id"])["Designing"]
    s2 = steps_of(client, H, F["comps"][1]["id"])["Designing"]
    for s in (s1, s2):
        client.post(f"/tasks/{s['id']}/assign", headers=H["admin"], json={"assignee_id": uid})
    assert client.post(f"/tasks/{s1['id']}/progress", headers=wh, json={"completed": 10}).status_code == 200      # completes
    assert client.post(f"/tasks/{s2['id']}/progress", headers=wh, json={"completed": 4, "rejected": 1, "note": "burr"}).status_code == 200
    client.post(f"/users/{uid}/award-xp", headers=H["admin"], json={"xp": 50, "reason": "Great attitude"})
    p = client.get(f"/users/{uid}/profile", headers=H["admin"]).json()
    assert p["user"]["full_name"] == "Pro" and p["user"]["job_title"] == "Designer" and p["user"]["role"] == "employee"
    assert p["stats"]["all"]["pieces"] == 14 and p["stats"]["all"]["rejected"] == 1 and p["stats"]["today"]["pieces"] == 14
    assert p["stats"]["all"]["quality_pct"] == round(100 * 14 / 15, 1)
    assert p["active_days"] == 1 and p["avg_pieces_per_active_day"] == 14
    assert len(p["daily"]) == 14 and p["daily"][-1]["pieces"] == 14
    assert p["stages"][0] == {"stage": "Designing", "pieces": 14, "rejected": 1}
    assert p["tasks"]["by_status"].get("completed") == 1 and len(p["tasks"]["open"]) == 1
    assert p["recent_activity"][0]["note"] == "burr" and p["recent_activity"][0]["order"] == "1001"
    assert p["bonus_awards"][0]["xp"] == 50 and p["bonus_awards"][0]["by"] == users["admin"].full_name
    assert p["gamification"]["xp"] > 50 and p["gamification"]["rank"] == 1 and any(a["title"] == "First Task" for a in p["gamification"]["achievements"])
    assert p["devices"][0]["device"] == "pytest" and p["last_login"] and p["last_active"]
    # visibility: yourself yes, a colleague no (no employees.read), admin yes
    assert client.get(f"/users/{uid}/profile", headers=wh).status_code == 200
    assert client.get(f"/users/{users['admin'].id}/profile", headers=wh).status_code == 403
    assert client.get(f"/users/{uid}/profile", headers=H["admin"]).status_code == 200
    assert client.get("/users/99999/profile", headers=H["admin"]).status_code == 404


def test_profile_of_a_brand_new_worker_is_empty_but_valid(client, H):
    uid, _ = employee(client, H, "fresh")
    p = client.get(f"/users/{uid}/profile", headers=H["owner"]).json()
    assert p["stats"]["all"]["pieces"] == 0 and p["stats"]["all"]["quality_pct"] is None and p["avg_pieces_per_active_day"] == 0
    assert p["recent_activity"] == [] and p["tasks"]["open"] == [] and p["last_active"] is None
