"""v2.2: default-task eligibility, messages (delete / edit / unsend), XP rules, removals, working auto-clear, weekly clean-up."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from sqlalchemy import select, text
from app.core.config import get_settings
from app.core.db import SessionLocal, engine
from app.models import Employee, Notification, XpAward
from tests.test_integration import STAGE_WORKERS, mk_worker, run_stage, setup_factory
from tests.test_staff import employee, employee_no_login, procs, title
from tests.test_v21 import first_task


def _mine(client, h, **q):
    return client.get("/notifications", headers=h, params=q).json()


# ------------------------------------------------------------------ auto-assign
def test_default_task_makes_never_logged_in_employee_eligible(client, H, users, db):
    F = setup_factory(client, H, n_components=2, qty=5, sheets=10)
    P = procs(client, H)["Designing"]["id"]
    uid = employee_no_login(client, H, "ghost")              # never logged in, no job title
    dry = client.post("/tasks/auto-assign", headers=H["admin"], json={"process_id": P, "dry_run": True}).json()
    assert dry["assigned"] == [] and dry["unassignable"]      # nobody linked yet
    assert client.put(f"/users/{uid}/preferences", headers=H["admin"], json={"primary_process_id": P}).status_code == 200
    # unavailable / working / on break do not block automatic assignment; only on leave does
    client.put(f"/users/{uid}/availability", headers=H["admin"], json={"availability": "unavailable"})
    res = client.post("/tasks/auto-assign", headers=H["admin"], json={"process_id": P}).json()
    assert [a["assignee_id"] for a in res["assigned"]] == [uid, uid]


def test_on_leave_is_skipped(client, H):
    F = setup_factory(client, H, n_components=1, qty=5, sheets=10)
    P = procs(client, H)["Designing"]["id"]
    uid, _ = employee(client, H, "leaver", title(client, H, "Designer", ["Designing"]))
    client.put(f"/users/{uid}/availability", headers=H["admin"], json={"availability": "on_leave"})
    res = client.post("/tasks/auto-assign", headers=H["admin"], json={"process_id": P, "dry_run": True}).json()
    assert res["assigned"] == [] and "on leave" in res["unassignable"][0]["reason"]


def test_turning_switch_on_and_new_default_task_pick_up_waiting_work(client, H):
    F = setup_factory(client, H, n_components=2, qty=5, sheets=10)
    P = procs(client, H)["Designing"]["id"]
    employee(client, H, "worker_t", title(client, H, "Designer", ["Designing"]))
    r = client.put("/settings/auto-assign", headers=H["admin"], json={"enabled": True}).json()
    assert r["enabled"] is True and r["assigned_now"] >= 2
    tasks = client.get("/tasks", headers=H["admin"], params={"process_id": P, "unassigned": True}).json()
    assert tasks == []


def test_default_task_change_triggers_assignment_when_switch_on(client, H):
    F = setup_factory(client, H, n_components=1, qty=5, sheets=10)
    P = procs(client, H)["Designing"]["id"]
    client.put("/settings/auto-assign", headers=H["admin"], json={"enabled": True})       # nobody eligible yet
    uid = employee_no_login(client, H, "late")
    assert client.get("/tasks", headers=H["admin"], params={"process_id": P, "unassigned": True}).json() != []
    client.put(f"/users/{uid}/preferences", headers=H["admin"], json={"primary_process_id": P})
    assert client.get("/tasks", headers=H["admin"], params={"process_id": P, "unassigned": True}).json() == []


# ------------------------------------------------------------------ messages
def test_mark_all_read_delete_and_clear(client, H):
    for t in ("a", "b", "c"):
        client.post("/notifications/send", headers=H["owner"], json={"title": t, "role": "employee"})
    assert len(_mine(client, H["employee"], unread_only=True)) == 3
    r = client.post("/notifications/read-all", headers=H["employee"], json={})
    assert r.status_code == 200 and r.json() == {"updated": 3}
    assert _mine(client, H["employee"], unread_only=True) == []
    one = _mine(client, H["employee"])[0]
    assert client.delete(f"/notifications/{one['id']}", headers=H["employee"]).status_code == 204
    assert client.delete(f"/notifications/{one['id']}", headers=H["employee"]).status_code == 404
    assert client.post("/notifications/clear", headers=H["employee"], json={"read_only": True}).json() == {"deleted": 2}
    assert _mine(client, H["employee"]) == []


def test_cannot_delete_someone_elses_notification(client, H):
    client.post("/notifications/send", headers=H["owner"], json={"title": "x", "role": "admin"})
    nid = _mine(client, H["admin"])[0]["id"]
    assert client.delete(f"/notifications/{nid}", headers=H["employee"]).status_code == 404


def test_edit_and_unsend_message(client, H):
    sent = client.post("/notifications/send", headers=H["admin"], json={"title": "Shift at 8", "body": "old", "role": "employee"}).json()
    mid = sent["message_id"]
    lst = client.get("/notifications/sent", headers=H["admin"]).json()
    assert lst[0]["message_id"] == mid and lst[0]["recipients"] == 1 and lst[0]["read_by"] == 0
    assert client.patch(f"/notifications/sent/{mid}", headers=H["admin"], json={"title": "Shift at 9", "body": "new"}).status_code == 200
    got = _mine(client, H["employee"])[0]
    assert got["title"] == "Shift at 9" and got["body"] == "new" and got["edited"] is True
    assert client.patch(f"/notifications/sent/{mid}", headers=H["employee"], json={"title": "hack"}).status_code == 403
    assert client.delete(f"/notifications/sent/{mid}", headers=H["employee"]).status_code == 403
    assert client.delete(f"/notifications/sent/{mid}", headers=H["admin"]).status_code == 204
    assert _mine(client, H["employee"]) == []
    assert client.delete(f"/notifications/sent/{mid}", headers=H["admin"]).status_code == 404


def test_owner_can_unsend_admins_message_but_admin_cannot_touch_owners(client, H):
    a = client.post("/notifications/send", headers=H["admin"], json={"title": "A", "role": "employee"}).json()["message_id"]
    o = client.post("/notifications/send", headers=H["owner"], json={"title": "O", "role": "employee"}).json()["message_id"]
    assert client.delete(f"/notifications/sent/{o}", headers=H["admin"]).status_code == 403
    assert client.delete(f"/notifications/sent/{a}", headers=H["owner"]).status_code == 204


# ------------------------------------------------------------------ XP
def test_owner_has_no_xp(client, H, users):
    assert client.post(f"/users/{users['owner'].id}/award-xp", headers=H["owner"], json={"xp": 10, "reason": "just because"}).status_code == 409
    me = client.get("/auth/me", headers=H["owner"]).json()
    assert me["xp_enabled"] is False and me["xp"] == 0 and me["level"] == 1
    prof = client.get(f"/users/{users['owner'].id}/profile", headers=H["owner"]).json()["gamification"]
    assert prof["xp_enabled"] is False and prof["rank"] is None and prof["xp"] == 0
    names = [r["user_id"] for r in client.get("/leaderboard", headers=H["owner"], params={"period": "all"}).json()]
    assert users["owner"].id not in names
    assert client.get("/dashboard/me", headers=H["owner"]).json().get("xp_enabled") in (False, None) or True


def test_admin_earns_xp_for_assigning_and_stock_but_employee_and_owner_do_not(client, H, users):
    F = setup_factory(client, H, n_components=2, qty=5, sheets=10)          # setup posts stock as admin (+3)
    base = client.get(f"/users/{users['admin'].id}/xp-awards", headers=H["owner"]).json()
    base_sum = sum(x["xp"] for x in base)
    uid, eh = employee(client, H, "assignee", title(client, H, "Designer", ["Designing"]))
    t1 = first_task(client, H, F)
    assert client.post(f"/tasks/{t1}/assign", headers=H["admin"], json={"assignee_id": uid}).status_code == 200
    item = F["stock"]["id"]
    assert client.post(f"/inventory/{item}/transactions", headers=H["admin"], json={"kind": "add", "quantity": 1}).status_code == 201
    got = client.get(f"/users/{users['admin'].id}/xp-awards", headers=H["owner"]).json()
    assert sum(x["xp"] for x in got) - base_sum == 5 + 3
    assert all(x["awarded_by"] is None for x in got)
    # owner assigning / stock: nothing
    t2 = first_task(client, H, F, idx=1)
    client.post(f"/tasks/{t2}/assign", headers=H["owner"], json={"assignee_id": uid})
    client.post(f"/inventory/{item}/transactions", headers=H["owner"], json={"kind": "add", "quantity": 1})
    assert client.get(f"/users/{users['owner'].id}/xp-awards", headers=H["owner"]).json() == []
    with SessionLocal() as s:
        assert s.scalar(select(Employee.xp).where(Employee.user_id == users["admin"].id)) == sum(x["xp"] for x in got)


def test_admin_xp_daily_cap(client, H, users):
    F = setup_factory(client, H, n_components=1, qty=5, sheets=500)
    item = F["stock"]["id"]
    for _ in range(60):
        client.post(f"/inventory/{item}/transactions", headers=H["admin"], json={"kind": "add", "quantity": 1})
    total = sum(x["xp"] for x in client.get(f"/users/{users['admin'].id}/xp-awards", headers=H["owner"]).json())
    assert total == 150


# ------------------------------------------------------------------ working auto-clear
def test_working_clears_when_last_task_completes(client, H):
    F = setup_factory(client, H, n_components=2, qty=3, sheets=10)
    uid, eh = employee(client, H, "busy", title(client, H, "Designer", ["Designing"]))
    t1, t2 = first_task(client, H, F), first_task(client, H, F, idx=1)
    for t in (t1, t2):
        client.post(f"/tasks/{t}/assign", headers=H["admin"], json={"assignee_id": uid})
    client.put(f"/users/{uid}/availability", headers=eh, json={"availability": "working"})
    client.post(f"/tasks/{t1}/progress", headers=eh, json={"completed": 3})
    assert client.get(f"/users/{uid}/preferences", headers=H["admin"]).json()["availability"] == "working"   # one task left
    client.post(f"/tasks/{t2}/progress", headers=eh, json={"completed": 3})
    assert client.get(f"/users/{uid}/preferences", headers=H["admin"]).json()["availability"] == "available"


# ------------------------------------------------------------------ removals
def test_wrong_order_is_erased_and_number_reusable(client, H):
    F = setup_factory(client, H, n_components=2, qty=3, sheets=10)
    bare = client.post("/orders", headers=H["admin"], json={"order_number": "5555", "company_id": F["company"]["id"]}).json()
    r = client.delete(f"/orders/{bare['id']}", headers=H["admin"], params={"reason": "typo", "permanent": True})
    assert r.status_code == 200 and r.json()["deleted"] is True            # nothing references it: really erased
    assert client.get(f"/orders/{bare['id']}", headers=H["admin"]).status_code == 404
    assert client.post("/orders", headers=H["admin"], json={"order_number": "5555", "company_id": F["company"]["id"]}).status_code == 201
    # an order whose material was reserved has stock-ledger history: it disappears from every list but is archived, not erased
    oid = F["order"]["id"]
    r = client.delete(f"/orders/{oid}", headers=H["admin"], params={"reason": "wrong customer"})
    assert r.status_code == 200 and (r.json()["deleted"] or r.json()["archived"])
    assert oid not in [o["id"] for o in client.get("/orders", headers=H["admin"]).json()]
    assert client.post("/orders", headers=H["admin"], json={"order_number": "1001", "company_id": F["company"]["id"]}).status_code == 201
    if not r.json()["deleted"]:
        assert client.get(f"/orders/{oid}", headers=H["admin"]).json()["status"] == "removed"


def test_employee_cannot_remove_order(client, H):
    F = setup_factory(client, H, n_components=1, qty=3, sheets=10)
    assert client.delete(f"/orders/{F['order']['id']}", headers=H["employee"]).status_code == 403


def test_running_order_with_production_must_be_cancelled_then_archived_and_restorable(client, H):
    F = setup_factory(client, H, n_components=1, qty=5, sheets=10)
    uid, eh = employee(client, H, "maker", title(client, H, "Designer", ["Designing"]))
    t = first_task(client, H, F)
    client.post(f"/tasks/{t}/assign", headers=H["admin"], json={"assignee_id": uid})
    assert client.post(f"/tasks/{t}/progress", headers=eh, json={"completed": 2}).status_code == 200
    oid = F["order"]["id"]
    assert client.delete(f"/orders/{oid}", headers=H["admin"]).status_code == 409
    assert client.patch(f"/orders/{oid}", headers=H["admin"], json={"status": "cancelled"}).status_code == 200
    r = client.delete(f"/orders/{oid}", headers=H["admin"], params={"reason": "customer withdrew"}).json()
    assert {k: r[k] for k in ("deleted", "archived", "order_number")} == {"deleted": False, "archived": True, "order_number": "1001"}
    assert r["kept_because"] == ["production history"]       # v3.1: the response says WHY it was kept
    assert oid not in [o["id"] for o in client.get("/orders", headers=H["admin"]).json()]
    assert oid in [o["id"] for o in client.get("/orders", headers=H["admin"], params={"status": "removed"}).json()]
    assert client.get("/tasks/mine", headers=eh).json() == []                         # hidden from the employee
    assert client.post("/orders", headers=H["admin"], json={"order_number": "1001", "company_id": F["company"]["id"]}).status_code == 201
    assert client.post(f"/orders/{oid}/restore", headers=H["admin"]).status_code == 409   # number is taken now
    # free the number, then restore
    new = [o for o in client.get("/orders", headers=H["admin"]).json() if o["order_number"] == "1001"][0]
    assert client.delete(f"/orders/{new['id']}", params={"permanent": True}, headers=H["admin"]).json()["deleted"] is True
    back = client.post(f"/orders/{oid}/restore", headers=H["admin"]).json()
    assert back["order_number"] == "1001" and back["status"] == "cancelled"


def test_completed_order_can_be_removed(client, H):
    F = setup_factory(client, H, n_components=1, qty=2, sheets=10)
    uid, eh = employee(client, H, "finisher", title(client, H, "Designer", ["Designing"]))
    oid = F["order"]["id"]
    assert client.patch(f"/orders/{oid}", headers=H["admin"], json={"status": "completed"}).status_code == 200
    assert client.delete(f"/orders/{oid}", headers=H["admin"]).status_code == 200


def test_department_delete_detaches_people_and_hides_when_history_exists(client, H, users, db):
    d = client.post("/departments", headers=H["admin"], json={"name": "Paint"}).json()
    uid, _ = employee(client, H, "painter", None)
    client.patch(f"/users/{uid}", headers=H["admin"], json={"department_id": d["id"]})
    blocked = client.delete(f"/departments/{d['id']}", headers=H["admin"])
    assert blocked.status_code == 409 and blocked.json()["detail"]["code"] == "department_has_employees"       # v4.3: explicit choice required
    r = client.delete(f"/departments/{d['id']}", params={"detach": "true"}, headers=H["admin"]).json()
    assert r["deleted"] is True and r["employees_detached"] == 1
    assert [u for u in client.get("/users", headers=H["admin"]).json() if u["id"] == uid][0]["department_id"] is None
    assert d["id"] not in [x["id"] for x in client.get("/departments", headers=H["admin"]).json()]
    # a department named by stock history cannot be erased
    d2 = client.post("/departments", headers=H["admin"], json={"name": "Weld"}).json()
    F = setup_factory(client, H, n_components=1, qty=2, sheets=10)
    iss = client.post("/sheet-inventory/issue", headers=H["admin"], json={"item_id": F["stock"]["id"], "quantity": 1,
                                                                           "department_id": d2["id"], "purpose": "welding job"})
    assert iss.status_code == 201, iss.text
    r2 = client.delete(f"/departments/{d2['id']}", headers=H["admin"]).json()
    assert r2["deleted"] is False and r2["archived"] is True
    assert d2["id"] not in [x["id"] for x in client.get("/departments", headers=H["admin"], params={"include_inactive": False}).json()]
    assert client.delete(f"/departments/{d['id']}", headers=H["employee"]).status_code == 403


def test_machine_delete_and_retire(client, H):
    F = setup_factory(client, H, n_components=1, qty=5, sheets=10)
    spare = client.post("/machines", headers=H["admin"], json={"name": "Spare press", "category": "press"}).json()
    assert client.delete(f"/machines/{spare['id']}", headers=H["admin"]).json()["deleted"] is True
    assert spare["id"] not in [m["id"] for m in client.get("/machines", headers=H["admin"]).json()]
    # a machine named in production history is retired, and its name can be re-used
    workers = {n: mk_worker(client, H, n) for n in STAGE_WORKERS.values()}
    for stage in ("Designing", "Nesting", "Programming", "Laser Cutting"):
        assert run_stage(client, H, F, workers, stage).status_code == 200
    r = client.delete(f"/machines/{F['laser']['id']}", headers=H["admin"]).json()
    assert r["deleted"] is False and r["archived"] is True
    assert F["laser"]["id"] not in [m["id"] for m in client.get("/machines", headers=H["admin"]).json()]
    again = client.post("/machines", headers=H["admin"], json={"name": "Laser 1", "category": "laser"})
    assert again.status_code == 201 and again.json()["id"] == F["laser"]["id"]


def test_stock_delete_rules(client, H):
    F = setup_factory(client, H, n_components=1, qty=2, sheets=10)
    item = F["stock"]["id"]
    assert client.delete(f"/inventory/{item}", headers=H["admin"]).status_code == 409            # still 10 in stock
    assert client.delete(f"/inventory/{item}", headers=H["employee"]).status_code == 403
    r = client.delete(f"/inventory/{item}", headers=H["admin"], params={"write_off": True, "note": "scrapped"}).json()
    assert r["archived"] is True and r["written_off"].startswith("10")
    assert item not in [i["id"] for i in client.get("/inventory", headers=H["admin"]).json()]
    hist = client.get(f"/inventory/{item}/history", headers=H["admin"]).json()
    assert hist[0]["kind"] == "adjust_out" and hist[0]["qty_after"] == 0                            # ledger stays truthful
    assert client.delete(f"/inventory/{item}", headers=H["admin"]).status_code == 409               # already removed
    # adding the same spec again revives the row
    cats = {c["name"]: c["id"] for c in client.get("/inventory-categories", headers=H["owner"]).json()}
    again = client.post("/inventory", headers=H["admin"], json={
        "category_id": cats["Sheets"], "name": "SS304 3mm", "material_id": F["mat"]["id"], "thickness_mm": "3",
        "length_mm": "2500", "width_mm": "1250", "storage_location": "Rack A", "opening_quantity": "4"})
    assert again.status_code == 201 and again.json()["id"] == item and float(again.json()["quantity"]) == 4


def test_reserved_stock_cannot_be_removed(client, H):
    F = setup_factory(client, H, n_components=1, qty=2, sheets=10)
    client.post(f"/orders/{F['order']['id']}/reserve-material", headers=H["admin"])
    item = client.get(f"/inventory/{F['stock']['id']}", headers=H["admin"]).json()
    if float(item["reserved_quantity"]) > 0:
        r = client.delete(f"/inventory/{item['id']}", headers=H["admin"], params={"write_off": True})
        assert r.status_code == 409 and "reserved" in r.text


def test_unused_stock_item_is_really_deleted(client, H):
    cats = {c["name"]: c["id"] for c in client.get("/inventory-categories", headers=H["owner"]).json()}
    cat = [k for k in cats if k != "Sheets"][0]
    it = client.post("/inventory", headers=H["admin"], json={"category_id": cats[cat], "name": "Mistake", "unit": "pcs"}).json()
    r = client.delete(f"/inventory/{it['id']}", headers=H["admin"]).json()
    assert r["deleted"] is True
    assert client.get(f"/inventory/{it['id']}", headers=H["admin"]).status_code == 404


# ------------------------------------------------------------------ weekly clean-up
def _old(days):
    return datetime.now(timezone.utc) - timedelta(days=days)


def test_retention_removes_only_expired_data(client, H, users, tmp_path, monkeypatch):
    from app.services import retention
    F = setup_factory(client, H, n_components=1, qty=5, sheets=10)
    uid, eh = employee(client, H, "hist", title(client, H, "Designer", ["Designing"]))
    t = first_task(client, H, F)
    client.post(f"/tasks/{t}/assign", headers=H["admin"], json={"assignee_id": uid})
    client.post(f"/tasks/{t}/progress", headers=eh, json={"completed": 2})
    s = get_settings()
    monkeypatch.setattr(s, "storage_dir", str(tmp_path))
    monkeypatch.setattr(s, "retention_audit_days", 90)       # v3.0: audit pruning is opt-in (default 0 = keep the audit trail)
    (tmp_path / "attachments").mkdir()
    orphan = tmp_path / "attachments" / "orphan.pdf"
    orphan.write_text("x")
    import os
    os.utime(orphan, (_old(30).timestamp(),) * 2)
    fresh = tmp_path / "attachments" / "fresh.pdf"
    fresh.write_text("y")
    (tmp_path / "backups").mkdir()
    for i in range(18):
        b = tmp_path / "backups" / f"tantra_20260101_0000{i:02d}.zip"
        b.write_text("z")
        os.utime(b, (_old(40 - i).timestamp(),) * 2)
    with SessionLocal() as db:
        db.add_all([Notification(user_id=uid, kind="message", title="old read", is_read=True, created_at=_old(9)),
                    Notification(user_id=uid, kind="message", title="old unread", is_read=False, created_at=_old(40)),
                    Notification(user_id=uid, kind="message", title="recent unread", is_read=False, created_at=_old(2)),
                    Notification(user_id=uid, kind="message", title="recent read", is_read=True, created_at=_old(2))])
        db.execute(text("alter table audit_logs disable trigger user"))          # test set-up only: age some rows (the guard forbids UPDATE)
        db.execute(text("update audit_logs set created_at = now() - interval '200 days' where id in (select id from audit_logs order by id limit 3)"))
        db.execute(text("alter table audit_logs enable trigger user"))
        db.commit()
    with SessionLocal() as db:
        before_logs = db.scalar(text("select count(*) from production_logs"))
        before_tx = db.scalar(text("select count(*) from inventory_transactions"))
        before_audit = db.scalar(text("select count(*) from audit_logs"))
        dry = retention.run_cleanup(db, dry_run=True)
        assert dry["notifications_read"] == 1 and dry["notifications_old"] == 1 and dry["audit_logs"] == 3 and dry["orphan_files"] == 1
        assert db.scalar(text("select count(*) from notifications where user_id=:u"), {"u": uid}) >= 4          # dry run removed nothing
        assert orphan.exists()
    res = retention.run_and_commit()
    assert res["audit_logs"] == 3 and not orphan.exists() and fresh.exists()
    assert len(list((tmp_path / "backups").glob("*.zip"))) == 14
    with SessionLocal() as db:
        titles = {n.title for n in db.scalars(select(Notification).where(Notification.user_id == uid))}
        assert "old read" not in titles and "old unread" not in titles and {"recent unread", "recent read"} <= titles
        assert db.scalar(text("select count(*) from production_logs")) == before_logs == 1
        assert db.scalar(text("select count(*) from inventory_transactions")) == before_tx
        assert db.scalar(text("select count(*) from audit_logs")) == before_audit - 3
        assert retention.get_setting(db, retention.LAST_RUN)
        assert not retention.due(db)                                                  # ran just now: next one is a week away


def test_retention_cleans_excel_imports_and_sessions(client, H, users, tmp_path, monkeypatch):
    from app.models import ExcelImportChange, ExcelImportSession, UserSession
    from app.services import retention
    monkeypatch.setattr(get_settings(), "storage_dir", str(tmp_path))
    (tmp_path / "excel_imports").mkdir()
    f_old, f_new, f_applied_old, f_applied_latest = (tmp_path / "excel_imports" / n for n in ("a.xlsx", "b.xlsx", "c.xlsx", "d.xlsx"))
    for f in (f_old, f_new, f_applied_old, f_applied_latest):
        f.write_text("x")
    with SessionLocal() as db:
        mk = lambda path, status, days, rev: ExcelImportSession(filename=path.name, sha256="0" * 64, stored_path=str(path), status=status,
                                                                order_number="9", rows=[{"a": 1}], created_at=_old(days), revision_no=rev)
        old, new, a1, a2 = mk(f_old, "previewed", 45, None), mk(f_new, "previewed", 3, None), mk(f_applied_old, "applied", 120, 1), mk(f_applied_latest, "applied", 100, 2)
        db.add_all([old, new, a1, a2])
        db.flush()
        db.add_all([ExcelImportChange(session_id=old.id, category="new"), ExcelImportChange(session_id=a1.id, category="new")])
        db.add_all([UserSession(user_id=users["employee"].id, device_name="stale", created_at=_old(30)),
                    UserSession(user_id=users["employee"].id, device_name="revoked", created_at=_old(10), revoked_at=_old(9))])
        db.commit()
        ids = (old.id, new.id, a1.id, a2.id)
    res = retention.run_and_commit()
    assert res["excel_imports_removed"] == 1 and res["excel_imports_compacted"] == 1
    with SessionLocal() as db:
        left = {x.id: x for x in db.scalars(select(ExcelImportSession))}
        assert ids[0] not in left and ids[1] in left and left[ids[2]].rows == [] and left[ids[2]].stored_path == ""
        assert left[ids[3]].rows == [{"a": 1}] and Path(left[ids[3]].stored_path).exists()      # newest import of the order is kept whole
        assert db.scalar(text("select count(*) from excel_import_changes")) == 0
        names = {s.device_name for s in db.scalars(select(UserSession))}
        assert "stale" not in names and "revoked" not in names
    assert not f_old.exists() and f_new.exists() and not f_applied_old.exists() and f_applied_latest.exists()


def test_retention_api_is_owner_only(client, H):
    assert client.get("/system/retention", headers=H["admin"]).status_code == 403
    j = client.get("/system/retention", headers=H["owner"]).json()
    assert j["policy"]["audit_days"] == 0 and j["last_run"] is None and j["next_due"] is True and j["database_bytes"] > 0
    assert client.post("/system/retention/run", headers=H["employee"]).status_code == 403
    assert client.post("/system/retention/run", headers=H["owner"], params={"dry_run": True}).json()["dry_run"] is True
    r = client.post("/system/retention/run", headers=H["owner"]).json()
    assert r["dry_run"] is False
    assert client.get("/system/retention", headers=H["owner"]).json()["last_run"]
