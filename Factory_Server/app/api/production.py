"""Task cards, task actions, progress & bulk updates, offline sync replay."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import current_user, has, require
from app.core.db import get_db
from app.models import Component, ComponentProcess, Notification, ProductionLog, Suborder, Order, User
from app.schemas.production import (AssignIn, BlockIn, BulkIn, HoldIn, IssueIn, ProgressIn, SyncBatchIn)
from app.services import production as prod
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
            "requires_machine": s.process.requires_machine}


def _task_query():
    return (select(ComponentProcess).join(Component).join(Suborder).join(Order)
            .where(ComponentProcess.is_enabled.is_(True))
            .order_by(Order.expected_delivery.nulls_last(), Component.priority, ComponentProcess.id))


@router.get("/tasks/mine")
def my_tasks(include_done: bool = False, db: Session = Depends(get_db), user: User = Depends(current_user)):
    q = _task_query().where(ComponentProcess.assigned_user_id == user.id)
    rows = [task_out(s) for s in db.scalars(q).unique()]
    if not include_done:
        rows = [r for r in rows if r["status"] != "completed"]
    return rows


@router.get("/tasks")
def list_tasks(assigned_user_id: int | None = None, process_id: int | None = None, status: str | None = None,
               order_id: int | None = None, unassigned: bool = False, limit: int = 300, offset: int = 0,
               db: Session = Depends(get_db), user: User = Depends(require("tasks.assign"))):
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
def assign(tid: int, body: AssignIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return task_out(prod.assign_step(db, tid, body.assignee_id, body.machine_id, user))


@router.post("/tasks/{tid}/start")
def start(tid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return task_out(prod.start_step(db, tid, user))


@router.post("/tasks/{tid}/hold")
def hold(tid: int, body: HoldIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return task_out(prod.hold_step(db, tid, user, body.on, body.reason))


@router.post("/tasks/{tid}/block")
def block(tid: int, body: BlockIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return task_out(prod.block_step(db, tid, user, body.blocked, body.reason))


@router.post("/tasks/{tid}/complete")
def complete(tid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return task_out(prod.mark_completed(db, tid, user))


@router.post("/tasks/{tid}/progress")
def progress(tid: int, body: ProgressIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    log = prod.update_progress(db, tid, user, **body.model_dump())
    step = db.get(ComponentProcess, tid)
    return {"log_id": log.id, "xp_awarded": log.xp_awarded, "task": task_out(step)}


@router.post("/tasks/bulk-progress")
def bulk_progress(body: BulkIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return prod.bulk_update(db, user, [i.model_dump() for i in body.items], body.atomic)


@router.post("/tasks/{tid}/report-issue", status_code=201)
def report_issue(tid: int, body: IssueIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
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
def task_logs(tid: int, db: Session = Depends(get_db), _=Depends(require("orders.read"))):
    rows = db.scalars(select(ProductionLog).where(ProductionLog.component_process_id == tid).order_by(ProductionLog.id))
    return [{"id": r.id, "user_id": r.user_id, "completed": r.completed_delta, "rejected": r.rejected_delta,
             "rework": r.rework_delta, "rejection_mode": r.rejection_mode, "status_after": r.status_after,
             "xp": r.xp_awarded, "note": r.note, "at": r.created_at} for r in rows]


# ------------------------------------------------------------------------------ offline replay
@router.post("/sync/batch")
def sync_batch(body: SyncBatchIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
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
def missed_notifications(since_id: int = 0, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """After reconnecting, a phone asks for everything it missed: GET /sync/notifications?since_id=<last id seen>."""
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id, Notification.id > since_id)
                      .order_by(Notification.id).limit(500))
    return [{"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "payload": n.payload,
             "is_read": n.is_read, "created_at": n.created_at} for n in rows]
