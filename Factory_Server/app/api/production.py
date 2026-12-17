"""Task cards, task actions, progress & bulk updates, offline sync replay."""
from fastapi import APIRouter, Depends, HTTPException
from datetime import date
from sqlalchemy.orm import object_session
from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from app.api.deps import current_user, has, require
from app.core.db import get_db
from app.models import Component, ComponentProcess, Notification, ProductionLog, Suborder, Order, User
from app.schemas.auth import AutoAssignIn, AutoAssignSetting, CancelTaskIn, ScheduleIn
from app.schemas.production import (AssignIn, BlockIn, BulkIn, HoldIn, IssueIn, ProgressIn, SyncBatchIn)
from app.services import assignment as asg
from app.services.settings import REQUIRE_MACHINE, require_machine_enabled, AUTO_ASSIGN, auto_assign_enabled, set_setting
from app.services import production as prod
from app.services import task_sharing as ts
from app.services import task_departments as td
from pydantic import BaseModel
from app.services.audit import audit
from app.services.notify import notify_permission

router = APIRouter(tags=["production"])


def task_out(s: ComponentProcess) -> dict:
    from app.api.orders import step_out
    c = s.component
    o = c.suborder.order
    return {**step_out(s), "task_id": s.id, "component_id": c.id, "component": c.name,
            "drawing_number": c.drawing_number, "company": o.company.name, "order_id": o.id,
            "order_number": o.order_number, "suborder_number": c.suborder.suborder_number,
            "delivery_deadline": c.delivery_date or c.suborder.delivery_date or o.expected_delivery,
            "priority": min(c.priority, c.suborder.priority, o.priority), "stage": s.process.name,
            "extra_departments": td.names_for(object_session(s), s.id),
            "requires_machine": s.process.requires_machine,
            "machine_required": bool(s.process.requires_machine and require_machine_enabled(object_session(s)))}


def _prio_key(r: dict):
    """Highest priority first (1 = urgent ... 4 = low), then nearest deadline, then workflow order. Priority is NEVER derived
    from creation or delivery date; those only break ties inside one priority level."""
    dl = r.get("delivery_deadline")
    return (r["priority"], dl is None, dl or date.max, r["task_id"])


def _task_query():
    return (select(ComponentProcess).join(Component).join(Suborder).join(Order)
            .where(ComponentProcess.is_enabled.is_(True), Order.status != "removed")
            .order_by(Order.expected_delivery.nulls_last(), Component.priority, ComponentProcess.id))


@router.get("/tasks/mine")
def my_tasks(include_done: bool = False, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    from app.models.production import TaskParticipant
    joined = select(TaskParticipant.component_process_id).where(TaskParticipant.user_id == user.id)
    q = _task_query().where(or_(ComponentProcess.assigned_user_id == user.id, ComponentProcess.id.in_(joined)))   # v4.1: shared tasks too
    rows = [task_out(s) for s in db.scalars(q).unique()]
    if not include_done:
        rows = [r for r in rows if r["status"] not in ("completed", "cancelled")]
    rows.sort(key=_prio_key)
    return rows


@router.get("/tasks")
def list_tasks(assigned_user_id: int | None = None, process_id: int | None = None, status: str | None = None,
               order_id: int | None = None, unassigned: bool = False, limit: int = 300, offset: int = 0,
               db: Session = Depends(get_db, scope="function"), user: User = Depends(require("tasks.assign"))):
    q = _task_query()
    if assigned_user_id:
        q = q.where(ComponentProcess.assigned_user_id == assigned_user_id)
    if unassigned:
        q = q.where(ComponentProcess.assigned_user_id.is_(None))
    if process_id:
        q = q.where(ComponentProcess.process_id == process_id)
    if status:
        q = q.where(ComponentProcess.status == status)
    if order_id:
        q = q.where(Suborder.order_id == order_id)
    out = []
    for s in db.scalars(q.limit(min(limit, 1000)).offset(offset)).unique():
        if prod.in_scope(db, user, s):  # supervisors only see their departments' processes
            out.append(task_out(s))
    return out


@router.post("/tasks/{tid}/assign")
def assign(tid: int, body: AssignIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    step = prod.assign_step(db, tid, body.assignee_id, body.machine_id, user, body.override_reason)
    out = task_out(step)
    if getattr(step, "skill_check", None):
        out["skill_check"] = step.skill_check
    return out


@router.get("/tasks/available")
def available(db: Session = Depends(get_db, scope="function"), user: User = Depends(require("tasks.claim"))):
    """AVAILABLE TASKS: unassigned tasks this employee is eligible for, most urgent first."""
    return [{**task_out(s), **extra} for s, extra in asg.available_tasks(db, user)]


@router.post("/tasks/{tid}/claim")
def claim(tid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(require("tasks.claim"))):
    """Atomic self-assignment; a concurrent claim by someone else gets 409."""
    return task_out(asg.claim_task(db, user, tid))


@router.post("/tasks/{tid}/join")
def join(tid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(require("tasks.claim"))):
    """v4.1: take part in a department task (also what 'claim' does when someone already leads it). Permanent: there is no leave."""
    return task_out(asg.claim_task(db, user, tid))


class ShareIn(BaseModel):
    user_id: int


@router.post("/tasks/{tid}/share")
def share(tid: int, body: ShareIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    """v4.1: a participant (or manager) brings another eligible department member onto the task."""
    step = prod.get_step_locked(db, tid)
    return {"added": ts.share(db, step, user, body.user_id), "participants": ts.participants(db, step)}


@router.get("/tasks/{tid}/participants")
def task_participants(tid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    step = db.get(ComponentProcess, tid)
    if not step:
        raise HTTPException(404, "Task step not found")
    if not (has(user, "tasks.assign") or has(user, "production.update_any") or ts.can_contribute(db, user, step)):
        raise HTTPException(403, "Not allowed")
    return ts.participants(db, step)


@router.get("/tasks/{tid}/colleagues")
def task_colleagues(tid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    step = db.get(ComponentProcess, tid)
    if not step:
        raise HTTPException(404, "Task step not found")
    if not (has(user, "tasks.assign") or ts.is_participant(db, step.id, user.id)):
        raise HTTPException(403, "Only a participant (or a manager) can share this task")
    return ts.colleagues(db, step, user)


class DepartmentAccessIn(BaseModel):
    department_id: int
    reason: str = ""


@router.get("/tasks/{tid}/departments")
def task_departments(tid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(require("tasks.assign"))):
    """V4.2: departments this one task was opened to (besides the process's own)."""
    step = db.get(ComponentProcess, tid)
    if not step:
        raise HTTPException(404, "Task step not found")
    return td.listing(db, step)


@router.put("/tasks/{tid}/departments")
def open_task_to_department(tid: int, body: DepartmentAccessIn, db: Session = Depends(get_db, scope="function"),
                            user: User = Depends(require("tasks.assign"))):
    """V4.2: let another department take this ONE task too (adds access; the normal eligibility stays). Reason required."""
    step = prod.get_step_locked(db, tid)
    if not prod.in_scope(db, user, step):
        raise HTTPException(403, "You may not change tasks for this process/department")
    added = td.add(db, user, step, body.department_id, body.reason)
    return {"added": added, "departments": td.listing(db, step)}


@router.delete("/tasks/{tid}/departments/{department_id}")
def close_task_to_department(tid: int, department_id: int, reason: str = "", db: Session = Depends(get_db, scope="function"),
                             user: User = Depends(require("tasks.assign"))):
    """V4.2: take that department's extra access away again. Anyone who already took part stays a participant."""
    step = prod.get_step_locked(db, tid)
    if not prod.in_scope(db, user, step):
        raise HTTPException(403, "You may not change tasks for this process/department")
    removed = td.remove(db, user, step, department_id, reason)
    if not removed:
        raise HTTPException(404, "That department has no extra access to this task")
    return {"removed": True, "departments": td.listing(db, step)}


@router.get("/tasks/department")
def department_tasks(include_done: bool = False, db: Session = Depends(get_db, scope="function"), user: User = Depends(require("tasks.claim"))):
    """v4.1: every open task of the processes this employee is eligible for - whoever else already works on it."""
    from app.models.production import TaskParticipant
    out = []
    for s in db.scalars(_task_query()).unique():
        if not include_done and s.status in ("completed", "cancelled"):
            continue
        if s.component.suborder.order.status not in ("open", "in_progress") or not ts.is_department_member(db, user, s):
            continue
        out.append({**task_out(s), "participants": len(ts.participants(db, s)), "i_joined": ts.is_participant(db, s.id, user.id)})
    return out


@router.post("/tasks/{tid}/cancel")
def cancel(tid: int, body: CancelTaskIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    return task_out(prod.cancel_step(db, tid, user, body.reason))


@router.patch("/tasks/{tid}/schedule")
def schedule(tid: int, body: ScheduleIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    from datetime import date as _d
    try:
        dd = _d.fromisoformat(body.delivery_date) if body.delivery_date else None
    except ValueError:
        raise HTTPException(422, "delivery_date must be YYYY-MM-DD")
    return task_out(prod.reschedule_step(db, tid, user, body.priority, dd, bool(body.delivery_date) or body.clear_date))


@router.post("/tasks/{tid}/start")
def start(tid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    return task_out(prod.start_step(db, tid, user))


@router.post("/tasks/{tid}/hold")
def hold(tid: int, body: HoldIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    return task_out(prod.hold_step(db, tid, user, body.on, body.reason))


@router.post("/tasks/{tid}/block")
def block(tid: int, body: BlockIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    return task_out(prod.block_step(db, tid, user, body.blocked, body.reason))


@router.post("/tasks/{tid}/complete")
def complete(tid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    return task_out(prod.mark_completed(db, tid, user))


@router.post("/tasks/{tid}/progress")
def progress(tid: int, body: ProgressIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    log = prod.update_progress(db, tid, user, **body.model_dump())
    step = db.get(ComponentProcess, tid)
    from app.services import undo
    return {"log_id": log.id, "xp_awarded": log.xp_awarded, "task": task_out(step), "undo": undo.window_info(db, log)}


@router.post("/tasks/updates/{log_id}/undo")
def undo_update(log_id: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    """v4.3: reverse your own latest update within 60 seconds (see services/undo.py for every safety rule)."""
    from app.services import undo
    res = undo.undo_log(db, user, log_id)
    return {**res, "task": task_out(db.get(ComponentProcess, res["task_id"]))}


@router.post("/tasks/bulk-progress")
def bulk_progress(body: BulkIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    return prod.bulk_update(db, user, [i.model_dump() for i in body.items], body.atomic)


@router.post("/tasks/{tid}/report-issue", status_code=201)
def report_issue(tid: int, body: IssueIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    step = db.get(ComponentProcess, tid)
    if not step:
        raise HTTPException(404, "Task not found")
    if not (has(user, "production.update_any") or step.assigned_user_id == user.id):
        raise HTTPException(403, "You are not assigned to this task")
    notify_permission(db, "tasks.assign", "issue_reported", f"Issue ({body.kind}): {step.component.name}",
                      body.description, {"step_id": step.id, "reported_by": user.id})
    audit(db, user, "task.issue", "component_process", step.id, {"kind": body.kind, "text": body.description})
    return {"reported": True}


@router.get("/tasks/{tid}/logs")
def task_logs(tid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    """Append-only activity history of a task step. Readable by managers (orders.read) and by everyone who may work on it (v4.1)."""
    step = db.get(ComponentProcess, tid)
    if not step:
        raise HTTPException(404, "Task step not found")
    if not (has(user, "orders.read") or ts.can_contribute(db, user, step)):
        raise HTTPException(403, "Not allowed")
    rows = list(db.scalars(select(ProductionLog).where(ProductionLog.component_process_id == tid).order_by(ProductionLog.id)))
    names = {u.id: (u.full_name, u.employee.id if u.employee else None) for u in db.scalars(select(User).join(
        ProductionLog, ProductionLog.user_id == User.id).where(ProductionLog.component_process_id == tid)).unique()}
    out, prev = [], None
    for r in rows:
        out.append({"id": r.id, "user_id": r.user_id, "employee": names.get(r.user_id, ("", None))[0],
                    "employee_id": names.get(r.user_id, ("", None))[1], "task_id": tid, "department": step.process.name,
                    "completed": r.completed_delta, "rejected": r.rejected_delta, "rework": r.rework_delta,
                    "rejection_mode": r.rejection_mode, "status_before": prev, "status_after": r.status_after,
                    "xp": r.xp_awarded, "note": r.note, "at": r.created_at})
        prev = r.status_after or prev
    return out


# ------------------------------------------------------------------------------ offline replay
@router.post("/sync/batch")
def sync_batch(body: SyncBatchIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    """Replay operations a phone queued while offline. Each op is validated by the SAME rules as a live call
    (the server stays the source of truth) and applied independently:
        applied   - saved
        duplicate - this client_op_id was already applied earlier (safe to drop from the phone's queue)
        rejected  - conflicts with current server state; `reason` explains; phone must show it to the user
    The batch itself never fails because of one bad op. Inventory is intentionally NOT replayable offline."""
    results = []
    for op in body.ops:
        sp = db.begin_nested()
        mark = len(db.info.get("events", []))
        try:
            if op.type == "progress":
                dup = db.scalar(select(ProductionLog.id).where(ProductionLog.client_op_id == op.client_op_id))
                if dup:
                    sp.rollback()
                    results.append({"client_op_id": op.client_op_id, "result": "duplicate", "log_id": dup})
                    continue
                data = ProgressIn(**{**op.data, "client_op_id": op.client_op_id}).model_dump()
                log = prod.update_progress(db, op.task_id, user, **data)
                results.append({"client_op_id": op.client_op_id, "result": "applied", "log_id": log.id})
            elif op.type == "start":
                prod.start_step(db, op.task_id, user)
                results.append({"client_op_id": op.client_op_id, "result": "applied"})
            else:  # issue
                data = IssueIn(**op.data)
                step = db.get(ComponentProcess, op.task_id)
                if not step:
                    raise HTTPException(404, "Task not found")
                notify_permission(db, "tasks.assign", "issue_reported", f"Issue ({data.kind}): {step.component.name}",
                                  data.description, {"step_id": step.id, "reported_by": user.id})
                results.append({"client_op_id": op.client_op_id, "result": "applied"})
            sp.commit()
        except HTTPException as e:
            sp.rollback()
            del db.info.get("events", [])[mark:]
            results.append({"client_op_id": op.client_op_id, "result": "rejected", "reason": e.detail})
        except Exception as e:  # validation errors in op.data etc.
            sp.rollback()
            del db.info.get("events", [])[mark:]
            results.append({"client_op_id": op.client_op_id, "result": "rejected", "reason": str(e)[:300]})
    return {"results": results}


@router.get("/sync/notifications")
def missed_notifications(since_id: int = 0, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    """After reconnecting, a phone asks for everything it missed: GET /sync/notifications?since_id=<last id seen>."""
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id, Notification.id > since_id)
                      .order_by(Notification.id).limit(500))
    return [{"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "payload": n.payload,
             "is_read": n.is_read, "created_at": n.created_at} for n in rows]


# ------------------------------------------------------------------------------ automatic assignment
@router.post("/tasks/auto-assign")
def auto_assign_tasks(body: AutoAssignIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(require("tasks.auto_assign"))):
    """Assign every UNASSIGNED task (optionally limited to one order / stage / list of tasks) to the least-busy eligible
    employee, lowest XP breaking ties. dry_run=true returns the plan without changing anything."""
    q = (select(ComponentProcess).join(Component).join(Suborder).join(Order)
         .where(ComponentProcess.assigned_user_id.is_(None), ComponentProcess.is_enabled.is_(True),
                ComponentProcess.status.notin_(("completed", "cancelled")), Order.status.in_(["open", "in_progress"])))
    if body.order_id:
        q = q.where(Suborder.order_id == body.order_id)
    if body.process_id:
        q = q.where(ComponentProcess.process_id == body.process_id)
    if body.task_ids:
        q = q.where(ComponentProcess.id.in_(body.task_ids))
    steps = list(db.scalars(q).unique())
    res = asg.auto_assign(db, user, steps, body.dry_run)
    if not body.dry_run:
        audit(db, user, "task.auto_assign_run", "component_process", "", {"assigned": len(res["assigned"]), "skipped": len(res["unassignable"])})
    return res


@router.get("/employees/workload")
def employee_workload(process_id: int | None = None, db: Session = Depends(get_db, scope="function"), _=Depends(require("tasks.assign"))):
    """Eligible employees (for a stage, if given) with open-task count and XP, in the order auto-assign would pick them."""
    return asg.workload(db, process_id)


@router.get("/settings/require-machine")
def get_require_machine(db: Session = Depends(get_db, scope="function"), _=Depends(current_user)):
    return {"enabled": require_machine_enabled(db)}


@router.put("/settings/require-machine")
def put_require_machine(body: AutoAssignSetting, db: Session = Depends(get_db, scope="function"), user: User = Depends(require("system.configure"))):
    """Owner switch: production entries on machine stages must say which machine was used."""
    set_setting(db, REQUIRE_MACHINE, "true" if body.enabled else "false")
    audit(db, user, "settings.require_machine", "settings", REQUIRE_MACHINE, {"enabled": body.enabled})
    return {"enabled": body.enabled}


@router.get("/settings/auto-assign")
def get_auto_assign(db: Session = Depends(get_db, scope="function"), _=Depends(require("tasks.assign"))):
    return {"enabled": auto_assign_enabled(db)}


@router.put("/settings/auto-assign")
def put_auto_assign(body: AutoAssignSetting, db: Session = Depends(get_db, scope="function"), user: User = Depends(require("tasks.auto_assign"))):
    """When ON, newly created tasks (new components, imports, duplicated orders, added stages) are assigned automatically."""
    set_setting(db, AUTO_ASSIGN, "true" if body.enabled else "false")
    audit(db, user, "settings.auto_assign", "settings", AUTO_ASSIGN, {"enabled": body.enabled})
    assigned_now = len(asg.assign_pending(db, user)["assigned"]) if body.enabled else 0   # pick up work already waiting
    return {"enabled": body.enabled, "assigned_now": assigned_now}
