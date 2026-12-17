"""v4.3 one-minute undo of a task update."""
import pytest
from sqlalchemy import text, select
from app.models import ComponentProcess, ProductionLog, AuditLog
from tests.test_integration import mk_worker, setup_factory, steps_of
from tests.test_production import F, W, assign, prog, ready_designing, step  # noqa: F401


def age_log(db, log_id, seconds):
    db.execute(text("alter table production_logs disable trigger user"))
    db.execute(text("update production_logs set created_at = now() - (:s || ' seconds')::interval where id=:i"), {"s": seconds, "i": log_id})
    db.execute(text("alter table production_logs enable trigger user"))
    db.commit()


def test_undo_reverses_exact_update_and_keeps_both_records(client, H, F, W, db):
    sid, ah = ready_designing(client, H, F, W)
    r = prog(client, ah, sid, completed=4).json()
    assert r["undo"]["window_seconds"] == 60 and r["undo"]["seconds_left"] > 50 and r["task"]["completed_qty"] == 4
    u = client.post(f"/tasks/updates/{r['log_id']}/undo", headers=ah)
    assert u.status_code == 200 and u.json()["task"]["completed_qty"] == 0 and u.json()["task"]["pending_qty"] == 10
    logs = db.scalars(select(ProductionLog).where(ProductionLog.component_process_id == sid).order_by(ProductionLog.id)).all()
    assert [(l.completed_delta, l.user_id == logs[0].user_id) for l in logs] == [(4, True), (-4, True)]      # original kept + reversal
    a = db.scalar(select(AuditLog).where(AuditLog.action == "task.undo"))
    assert a.detail["original_log_id"] == r["log_id"] and a.detail["reversal_log_id"] == logs[1].id
    assert client.post(f"/tasks/updates/{r['log_id']}/undo", headers=ah).status_code == 409           # no second undo


def test_undo_expires_after_60_seconds(client, H, F, W, db):
    sid, ah = ready_designing(client, H, F, W)
    r = prog(client, ah, sid, completed=2).json()
    age_log(db, r["log_id"], 61)
    x = client.post(f"/tasks/updates/{r['log_id']}/undo", headers=ah)
    assert x.status_code == 409 and "60" in x.json()["detail"]
    assert step(client, H, F, 0, "Designing")["completed_qty"] == 2


def test_undo_only_by_the_author_and_never_bypasses_permissions(client, H, F, W, db):
    sid, ah = ready_designing(client, H, F, W)
    r = prog(client, ah, sid, completed=3).json()
    assert client.post(f"/tasks/updates/{r['log_id']}/undo", headers=W["bob"][1]).status_code == 403
    assert client.post(f"/tasks/updates/{r['log_id']}/undo", headers=H["admin"]).status_code == 403   # admins use corrections
    assert client.post(f"/tasks/updates/{r['log_id']}/undo").status_code == 401
    assert client.post("/tasks/updates/99999/undo", headers=ah).status_code == 404
    assert step(client, H, F, 0, "Designing")["completed_qty"] == 3


def test_conflict_when_someone_else_updated_afterwards(client, H, F, W, db):
    sid, ah = ready_designing(client, H, F, W)
    first = prog(client, ah, sid, completed=2).json()
    assign(client, H, sid, W["bob"][0])                                    # admin hands the task to bob
    assert prog(client, W["bob"][1], sid, completed=1).status_code == 200
    x = client.post(f"/tasks/updates/{first['log_id']}/undo", headers=ah)
    assert x.status_code == 409 and "after you" in x.json()["detail"]
    assert step(client, H, F, 0, "Designing")["completed_qty"] == 3                                    # nothing changed


def test_undo_of_a_completing_update_reopens_the_task(client, H, F, W, db):
    sid, ah = ready_designing(client, H, F, W)
    r = prog(client, ah, sid, completed=10).json()
    assert r["task"]["status"] == "completed"
    u = client.post(f"/tasks/updates/{r['log_id']}/undo", headers=ah)
    assert u.status_code == 200 and u.json()["task"]["status"] in ("in_progress", "assigned", "not_started")
    assert u.json()["task"]["completed_qty"] == 0


def test_undo_refused_when_next_stage_already_worked(client, H, F, W, db):
    sid, ah = ready_designing(client, H, F, W)
    r = prog(client, ah, sid, completed=10).json()
    nest = step(client, H, F, 0, "Nesting")
    assign(client, H, nest["id"], W["alice"][0])
    assert prog(client, ah, nest["id"], completed=1).status_code == 200
    # the undo target is no longer the latest entry of ITS step? it is, but a later stage has started on top of it
    x = client.post(f"/tasks/updates/{r['log_id']}/undo", headers=ah)
    assert x.status_code == 409 and "already started" in x.json()["detail"]


def test_undo_reverses_xp(client, H, F, W, db, legacy_xp):
    sid, ah = ready_designing(client, H, F, W)
    r = prog(client, ah, sid, completed=5).json()
    assert r["xp_awarded"] > 0
    uid = W["alice"][0]
    from app.models import Employee
    db.expire_all()
    mid = db.scalar(select(Employee.xp).where(Employee.user_id == uid))
    assert mid >= r["xp_awarded"]
    assert client.post(f"/tasks/updates/{r['log_id']}/undo", headers=ah).status_code == 200
    db.expire_all()
    assert db.scalar(select(Employee.xp).where(Employee.user_id == uid)) == mid - r["xp_awarded"]   # the entry's own XP is gone (the one-off 'First Task' achievement bonus is a separate record)
