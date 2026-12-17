"""Production engine: assignment, progress updates, bulk updates, status rules, material consumption, XP.

Invariants (all enforced server-side so a modified phone app cannot break them):
  * only assigned worker (or someone with production.update_any in scope) may update a step
  * dependencies are respected unless an authorised user overrode them
  * no overproduction without permission + explicit flag
  * every update appends an immutable ProductionLog row (who / when / how many)
  * client_op_id makes offline replays idempotent
"""
from datetime import date, datetime, timezone
from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.api.deps import has
from app.models import (Achievement, Component, ComponentProcess, DepartmentProcess, Employee, Machine, Order,
                        ProductionLog, Suborder, User, UserAchievement, MaterialReservation)
from app.services import inventory as inv
from app.services.audit import audit
from app.services.settings import require_machine_enabled
from app.services.events import emit
from app.services.notify import notify_permission, notify_users
from app.services.workflow import dependency_state, enabled_steps
from app.services.xp import level_for_xp
from app.services import xp_ledger
from app.services import anomaly, skills
from app.core.permissions import NON_FLOOR_ROLES

REJECTION_MODES = ("subtract", "remake")


def _now():
    return datetime.now(timezone.utc)


# --------------------------------------------------------------------------- access & lookup
def get_step_locked(db: Session, step_id: int) -> ComponentProcess:
    step = db.scalar(select(ComponentProcess).where(ComponentProcess.id == step_id)
                     .with_for_update(of=ComponentProcess))
    if not step:
        raise HTTPException(404, "Task step not found")
    return step


def in_scope(db: Session, user: User, step: ComponentProcess) -> bool:
    """Owner/admin: everything. Others: only processes mapped to their department (unmapped = open to all)."""
    if user.role.rank >= 80:
        return True
    depts = set(db.scalars(select(DepartmentProcess.department_id).where(
        DepartmentProcess.process_id == step.process_id)))
    if not depts:
        return True
    if user.employee and user.employee.department_id in depts:
        return True
    from app.services import task_departments as td        # V4.2: a department the task was opened to may manage it too
    return bool(user.employee and user.employee.department_id in td.extra_department_ids(db, step.id))


def _authorise_update(db: Session, user: User, step: ComponentProcess, join: bool = True):
    if has(user, "production.update_any") and in_scope(db, user, step):
        return
    if has(user, "production.update_own"):
        from app.services import task_sharing as ts
        if step.assigned_user_id == user.id or ts.is_participant(db, step.id, user.id):
            return
        if ts.is_department_member(db, user, step):       # v4.1: shared work - the first update by a department member makes them a participant
            if join:
                ts.ensure_participant(db, step, user, "first_update")
            return
    raise HTTPException(403, "You are not eligible for this task (it belongs to another department)")


# --------------------------------------------------------------------------- status & roll-ups
def compute_status(step: ComponentProcess) -> str:
    if step.status in ("on_hold", "blocked"):
        return step.status  # only explicit actions leave these states
    target = step.effective_required
    if step.completed_qty >= target:
        return "rework_required" if step.rework_qty > 0 else "completed"
    if step.rework_qty > 0:
        return "rework_required"
    if step.completed_qty > 0:
        return "partially_completed"
    if step.started_at:
        return "in_progress"
    return "assigned" if step.assigned_user_id else "not_started"


def recompute_component(db: Session, comp: Component):
    steps = enabled_steps(comp)
    finals = [s for s in steps if s.process.is_final]
    final = finals[-1] if finals else (steps[-1] if steps else None)
    comp.completed_qty = final.completed_qty if final else 0
    comp.rejected_qty = sum(s.rejected_qty for s in comp.steps)
    comp.rework_qty = sum(s.rework_qty for s in comp.steps)
    comp.written_off_qty = sum(s.written_off_qty for s in steps)


def recompute_order_status(db: Session, order: Order):
    comps = db.scalars(select(Component).join(Suborder).where(Suborder.order_id == order.id,
                                                              Component.lifecycle != "cancelled")).unique().all()
    if order.status in ("cancelled", "removed") or not comps:
        return
    all_done = all(c.completed_qty >= c.required_qty - c.written_off_qty for c in comps)
    started = any(s.started_at for c in comps for s in c.steps)
    new = "completed" if all_done else "in_progress" if started else "open"
    if new != order.status:
        order.status = new
        emit(db, "order.status", {"order_id": order.id, "status": new}, permission="orders.read")
        if new == "completed":
            notify_permission(db, "tasks.assign", "order_completed", f"Order {order.order_number} completed")


# --------------------------------------------------------------------------- assignment & lifecycle
def assign_unchecked(db: Session, step: ComponentProcess, assignee_id: int | None, machine_id: int | None, user: User,
                     auto: bool = False) -> ComponentProcess:
    """The assignment itself, without permission checks (callers decide who may do it)."""
    changed = step.assigned_user_id != assignee_id
    previous = step.assigned_user_id
    step.assigned_user_id = assignee_id
    if machine_id is not None:
        step.machine_id = machine_id
    if assignee_id and step.status == "not_started":
        step.status = "assigned"
    if assignee_id is None and step.status == "assigned" and not step.started_at:
        step.status = "not_started"
    audit(db, user, "task.auto_assign" if auto else "task.assign", "component_process", step.id,
          {"assignee": assignee_id, "previous": previous, "machine": machine_id})
    if changed and previous and previous != assignee_id:
        notify_users(db, [previous], "task_unassigned", "Task reassigned",
                     f"{step.process.name}: {step.component.name} was reassigned", {"step_id": step.id})
    if assignee_id:     # v4.1: the assignee is a participant too (previous assignees stay participants - history is never removed)
        from app.services import task_sharing as ts
        a = db.get(User, assignee_id)
        if a:
            ts.ensure_participant(db, step, a, "admin_assign", record_audit=False)
    if changed and assignee_id:
        notify_users(db, [assignee_id], "task_assigned", "New task assigned",
                     f"{step.process.name}: {step.component.name}", {"step_id": step.id})
        from app.services.xp_awards import award_admin_activity  # administrators earn XP for assigning work
        award_admin_activity(db, user, "assign", f"{step.process.name} / {step.component.name}")
    emit(db, "task.changed", {"step_id": step.id, "status": step.status}, permission="orders.read")
    db.flush()  # persist now: callers such as create_component call db.refresh(), which would discard unflushed changes
    return step


def assign_step(db: Session, step_id: int, assignee_id: int | None, machine_id: int | None, user: User,
                override_reason: str | None = None):
    step = get_step_locked(db, step_id)
    if not (has(user, "tasks.assign") and in_scope(db, user, step)):
        raise HTTPException(403, "You may not assign tasks for this process/department")
    if assignee_id is not None:
        assignee = db.get(User, assignee_id)
        if not assignee or not assignee.is_active:
            raise HTTPException(422, "Assignee not found or inactive")
    if machine_id is not None and not db.get(Machine, machine_id):
        raise HTTPException(422, "Machine not found")
    warning = skills.check_assignment(db, step, assignee, user, override_reason) if assignee_id is not None else None
    result = assign_unchecked(db, step, assignee_id, machine_id, user)
    result.skill_check = warning      # transient attribute read by the API layer
    return result


def start_step(db: Session, step_id: int, user: User):
    step = get_step_locked(db, step_id)
    _authorise_update(db, user, step)
    if not step.is_enabled:
        raise HTTPException(409, "This step is disabled for the component")
    dep = dependency_state(step)
    if not dep["ok"]:
        raise HTTPException(409, f"Dependency not met. {dep['reason']}")
    if step.status in ("completed", "blocked"):
        raise HTTPException(409, f"Cannot start a step that is {step.status}")
    step.started_at = step.started_at or _now()
    step.status = "in_progress" if step.status in ("not_started", "assigned", "on_hold") else step.status
    step.status = compute_status(step) if step.status != "on_hold" else "in_progress"
    from app.services import handover
    handover.on_step_started(db, step, user)
    emit(db, "task.changed", {"step_id": step.id, "status": step.status}, permission="orders.read")
    return step


def hold_step(db: Session, step_id: int, user: User, on: bool, reason: str = ""):
    step = get_step_locked(db, step_id)
    _authorise_update(db, user, step)
    if on:
        step.status = "on_hold"
    else:
        step.status = "in_progress"  # fall through to computed status below
        step.status = compute_status(step)
    step.notes = (step.notes + f"\n[{_now():%Y-%m-%d %H:%M}] {'HOLD' if on else 'RESUME'}: {reason}").strip()
    emit(db, "task.changed", {"step_id": step.id, "status": step.status}, permission="orders.read")
    return step


def block_step(db: Session, step_id: int, user: User, blocked: bool, reason: str = ""):
    step = get_step_locked(db, step_id)
    _authorise_update(db, user, step)
    if blocked:
        if not reason.strip():
            raise HTTPException(422, "A reason is required when blocking a task")
        step.status = "blocked"
        notify_permission(db, "tasks.assign", "task_blocked", f"Task blocked: {step.component.name}",
                          f"{step.process.name} - {reason}", {"step_id": step.id})
    else:
        step.status = "in_progress"
        step.status = compute_status(step)
    step.notes = (step.notes + f"\n[{_now():%Y-%m-%d %H:%M}] {'BLOCKED' if blocked else 'UNBLOCKED'}: {reason}").strip()
    audit(db, user, "task.block" if blocked else "task.unblock", "component_process", step.id, {"reason": reason})
    emit(db, "task.changed", {"step_id": step.id, "status": step.status}, permission="orders.read")
    return step


def mark_completed(db: Session, step_id: int, user: User):
    step = get_step_locked(db, step_id)
    _authorise_update(db, user, step, join=step.status != "completed")   # pressing "complete" on a finished task is not work
    if step.pending_qty > 0:
        raise HTTPException(409, f"{step.pending_qty} piece(s) still pending - update progress first")
    prior = step.status
    step.status = "in_progress" if step.status in ("on_hold", "blocked") else step.status
    step.status = compute_status(step)
    if step.status == "completed" and not step.completed_at:
        step.completed_at = _now()
    if step.status != prior:
        _after_status_change(db, step, user)
    emit(db, "task.changed", {"step_id": step.id, "status": step.status}, permission="orders.read")
    return step


def _clear_working(db: Session, step: ComponentProcess):
    """v2.2: 'Working' is removed automatically once the employee has no unfinished task left."""
    from app.services.assignment import open_task_counts
    uid = step.assigned_user_id
    if not uid:
        return
    emp = db.scalar(select(Employee).where(Employee.user_id == uid))
    if emp is None or emp.availability != "working":
        return
    db.flush()
    if open_task_counts(db).get(uid, 0) == 0:
        emp.availability = "available"
        emit(db, "employee.availability", {"user_id": uid, "availability": "available"}, permission="employees.read")
        emit(db, "profile.changed", {"user_id": uid}, users=[uid])


def _after_status_change(db: Session, step: ComponentProcess, user: User):
    """v3.1: a completed step no longer sends its own notices. The STAGE (this process for the whole order) decides:
    grouped progress / one completion notice / handover to the next stage / order-based XP (services/handover.py)."""
    if step.status == "completed":
        step.completed_at = step.completed_at or _now()
        # v4.1: record WHO completed it. This hook only runs when the status actually CHANGES to completed, so a repeated
        # "complete" is a no-op and never creates a second record; earlier history is untouched.
        from app.services.audit import audit
        audit(db, user, "task.completed", "component_process", step.id, {"completed_by": user.id, "process": step.process.name})
        _clear_working(db, step)
        from app.services import handover
        handover.after_step_completed(db, step, user)


# --------------------------------------------------------------------------- progress update
def update_progress(db: Session, step_id: int, user: User, completed: int = 0, rejected: int = 0, rework: int = 0,
                    rejection_mode: str = "remake", note: str = "", machine_id: int | None = None,
                    override_overproduction: bool = False, client_op_id: str | None = None) -> ProductionLog:
    if client_op_id:
        prior = db.scalar(select(ProductionLog).where(ProductionLog.client_op_id == client_op_id))
        if prior:
            return prior  # idempotent replay of an offline-queued update
    if rejection_mode not in REJECTION_MODES:
        raise HTTPException(422, f"rejection_mode must be one of {REJECTION_MODES}")
    if rejected < 0:
        raise HTTPException(422, "rejected cannot be negative")
    if completed < 0 and not (has(user, "production.update_any") and note.strip()):
        raise HTTPException(422, "Negative corrections need production.update_any and a note")
    if completed == 0 and rejected == 0 and rework == 0:
        raise HTTPException(422, "Nothing to update")

    step = get_step_locked(db, step_id)
    _authorise_update(db, user, step)
    if not step.is_enabled:
        raise HTTPException(409, "This step is disabled for the component")
    if step.status in ("on_hold", "blocked"):
        raise HTTPException(409, f"Task is {step.status}; resume it before recording production")
    mid = machine_id or step.machine_id
    if not mid and step.process.requires_machine and require_machine_enabled(db):
        raise HTTPException(422, f"Select the machine used for {step.process.name}")
    if mid:
        m = db.get(Machine, mid)
        if m is None:
            raise HTTPException(422, "Machine not found")
        if m.status in ("faulty", "maintenance"):
            raise HTTPException(409, f"Machine '{m.name}' is {m.status}")

    dep = dependency_state(step)
    if not dep["ok"]:
        raise HTTPException(409, f"Dependency not met. {dep['reason']}")

    # --- apply rejection policy first so the target (effective_required) is current -------------
    new_rework = step.rework_qty + rework
    if new_rework < 0:
        raise HTTPException(422, "Rework cannot go below zero")
    if rejection_mode == "subtract":
        step.written_off_qty += rejected  # rejected pieces leave the target: they will NOT be remade
    new_completed = step.completed_qty + completed
    if new_completed < 0:
        raise HTTPException(422, "Completed cannot go below zero")
    if dep["limit"] is not None and new_completed > dep["limit"] and not step.dependency_override_by:
        raise HTTPException(409, f"Only {dep['limit']} piece(s) have arrived from the previous step")
    if new_completed > step.effective_required:
        if not (override_overproduction and has(user, "production.overproduce")):
            raise HTTPException(409, f"Overproduction: {new_completed} > target {step.effective_required}. "
                                     "Needs production.overproduce permission and override flag")
    step.completed_qty = new_completed
    step.rejected_qty += rejected
    step.rework_qty = new_rework
    first_work = step.started_at is None
    if machine_id:
        step.machine_id = machine_id
    if note:
        step.notes = (step.notes + f"\n[{_now():%Y-%m-%d %H:%M} {user.username}] {note}").strip()
    step.started_at = step.started_at or _now()

    old_status = step.status
    step.status = "in_progress"  # clear stale state, then derive
    step.status = compute_status(step)
    if step.status == "completed":
        step.completed_at = step.completed_at or _now()
    elif old_status == "completed":
        step.completed_at = None  # a correction re-opened it

    # --- material: draw from the order's reservation at the stage flagged consumes_material -----
    if step.process.consumes_material and (max(completed, 0) + rejected) > 0:
        _consume_material(db, step, user, max(completed, 0), rejected, client_op_id)
        if step.status == "completed":
            inv.release_component_reservations(db, step.component_id, user, "Leftover released after cutting")

    # --- XP (derived data only; never alters production quantities) -----------------------------
    comp = step.component
    on_time = comp.delivery_date is None or date.today() <= comp.delivery_date
    shares = skills.contribution_shares(db, step.id)         # manager-set split of a shared task (usually empty)
    xp, xp_details, xp_pending = xp_ledger.compute_for_update(db, user, step, completed, rejected, rework, on_time,
                                                              team=1.0 if len(shares) > 1 else None)
    log = ProductionLog(component_process_id=step.id, user_id=user.id, machine_id=mid, completed_delta=completed,
                        rejected_delta=rejected, rework_delta=rework, rejection_mode=rejection_mode if rejected else "",
                        status_after=step.status, xp_awarded=xp, note=note,
                        override_overproduction=bool(override_overproduction and new_completed > step.effective_required),
                        client_op_id=client_op_id)
    db.add(log)
    db.flush()
    xp_ledger.record_award(db, user, log.id, xp, xp_details, xp_pending, split=shares or None)
    for uid in ([u for u, _ in shares] or [user.id]):                       # skill profile feed (never from XP)
        skills.record_production(db, uid, step.process_id, step.process.complexity, max(completed, 0), rejected, rework)
    _award(db, user, max(completed, 0))
    anomaly.check_update(db, log, step.effective_required)                  # record-only flags, never blocks

    recompute_component(db, comp)
    recompute_order_status(db, comp.suborder.order)
    from app.services import handover
    if first_work:
        handover.on_step_started(db, step, user, note)
    if rework > 0:                                   # urgent issues stay individual notices (never grouped)
        handover.notify_issue(db, step, user, "rework_issue", f"{rework} piece(s) need rework" + (f" - {note}" if note else ""))
    elif rejected > 0:
        handover.notify_issue(db, step, user, "reject_issue", f"{rejected} piece(s) rejected" + (f" - {note}" if note else ""))
    if step.status != old_status:
        _after_status_change(db, step, user)
    emit(db, "production.updated", {"step_id": step.id, "component_id": comp.id, "completed": step.completed_qty,
                                    "pending": step.pending_qty, "status": step.status}, permission="orders.read")
    return log


def _consume_material(db: Session, step: ComponentProcess, user: User, good: int, bad: int, op: str | None):
    resv = db.scalars(select(MaterialReservation).where(
        MaterialReservation.component_id == step.component_id, MaterialReservation.status == "active")).all()
    units = good + bad
    trace = dict(department_id=user.employee.department_id if user.employee else None,
                 order_id=step.component.suborder.order_id, component_id=step.component_id,
                 purpose=f"{step.process.name} production")
    for r in resv:
        share = inv.q(r.quantity * Decimal(units) / Decimal(step.required_qty))
        share = min(share, r.quantity - r.consumed)
        if share <= 0:
            continue
        good_part = inv.q(share * Decimal(good) / Decimal(units)) if units else Decimal(0)
        bad_part = share - good_part
        if good_part > 0:
            inv.post_transaction(db, r.item_id, "consume", good_part, user=user, ref_type="component_process",
                                 ref_id=step.id, note="Material consumed (good pieces)", from_reservation=True,
                                 client_op_id=f"{op}:c{r.id}" if op else None, **trace)
        if bad_part > 0:
            inv.post_transaction(db, r.item_id, "scrap", bad_part, user=user, ref_type="component_process",
                                 ref_id=step.id, note="Material scrapped (rejected pieces)", from_reservation=True,
                                 client_op_id=f"{op}:s{r.id}" if op else None, **trace)
        r.consumed += share
        if r.consumed >= r.quantity:
            r.status = "consumed"


def _award(db: Session, user: User, pieces: int):
    emp = db.scalar(select(Employee).where(Employee.user_id == user.id))
    if not emp or user.is_non_floor:   # the owner never earns XP, streaks or achievements
        return
    today = date.today()
    last = emp.last_active_date.date() if emp.last_active_date else None
    if last != today:
        emp.streak_days = emp.streak_days + 1 if last and (today - last).days == 1 else 1
        emp.last_active_date = _now()
    total_pieces = db.scalar(select(func.coalesce(func.sum(ProductionLog.completed_delta), 0))
                             .where(ProductionLog.user_id == user.id)) or 0
    earned = []
    if total_pieces > 0:
        earned.append("first_task")
    if total_pieces >= 100:
        earned.append("hundred_pieces")
    if emp.streak_days >= 5:
        earned.append("streak_5")
    if xp_ledger.get_mode(db) == "order":       # v3.1: no XP for piece counts or for a first partial update; consistency still counts
        earned = [c for c in earned if c == "streak_5"]
    for code in earned:
        ach = db.scalar(select(Achievement).where(Achievement.code == code))
        if ach and not db.scalar(select(UserAchievement).where(UserAchievement.user_id == user.id,
                                                              UserAchievement.achievement_id == ach.id)):
            db.add(UserAchievement(user_id=user.id, achievement_id=ach.id))
            xp_ledger.post_external(db, user.id, "bonus", ach.xp_reward, f"Achievement: {ach.title}",
                                    key=f"ach:{user.id}:{ach.code}")
            notify_users(db, [user.id], "achievement", f"Achievement unlocked: {ach.title}", ach.description)


# --------------------------------------------------------------------------- bulk
def bulk_update(db: Session, user: User, items: list[dict], atomic: bool = True) -> dict:
    """Apply many updates from one screen. atomic=True: any failure rolls back everything and returns every
    error at once; atomic=False: valid items are saved, invalid ones are reported."""
    results, errors = [], []
    for idx, it in enumerate(items):
        mark = len(db.info.get("events", []))
        sp = db.begin_nested()
        try:
            log = update_progress(db, user=user, **it)
            sp.commit()
            results.append({"index": idx, "step_id": it["step_id"], "ok": True, "log_id": log.id,
                            "status": log.status_after})
        except HTTPException as e:
            sp.rollback()
            del db.info.get("events", [])[mark:]  # drop events queued by the rolled-back item
            errors.append({"index": idx, "step_id": it.get("step_id"), "ok": False, "error": e.detail})
    if errors and atomic:
        raise HTTPException(422, {"message": "Bulk update rejected; nothing was saved", "errors": errors})
    return {"saved": len(results), "failed": len(errors), "results": results + errors}


# --------------------------------------------------------------------------- v2.1 admin task actions
def cancel_step(db: Session, step_id: int, user: User, reason: str) -> ComponentProcess:
    """Cancel a task WITH a reason. Only a task with no recorded production can be cancelled (history is never erased);
    the step is switched off exactly like a disabled step, so dependencies and roll-ups ignore it."""
    from app.services.workflow import log_history
    step = get_step_locked(db, step_id)
    if not (has(user, "tasks.assign") and in_scope(db, user, step)):
        raise HTTPException(403, "You may not cancel tasks for this process/department")
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise HTTPException(422, "A reason is required to cancel a task")
    if step.status in ("completed", "cancelled"):
        raise HTTPException(409, f"Task is already {step.status}")
    if step.completed_qty > 0 or step.rejected_qty > 0:
        raise HTTPException(409, "This task already has production recorded and cannot be cancelled")
    previous = step.assigned_user_id
    step.status, step.is_enabled, step.cancel_reason = "cancelled", False, reason
    log_history(db, step.component, user, "cancelled", {"process": step.process.name, "reason": reason})
    audit(db, user, "task.cancel", "component_process", step.id, {"reason": reason, "assignee": previous})
    if previous:
        notify_users(db, [previous], "task_cancelled", "Task cancelled", f"{step.process.name}: {step.component.name} - {reason}",
                     {"step_id": step.id})
    emit(db, "task.changed", {"step_id": step.id, "status": step.status}, permission="orders.read")
    db.flush()
    from app.services import handover
    handover.after_workflow_change(db, step, user)
    return step


def reschedule_step(db: Session, step_id: int, user: User, priority: int | None, delivery_date, set_date: bool) -> ComponentProcess:
    """Change priority / deadline of the task's component (they live on the component, so all its tasks follow)."""
    step = get_step_locked(db, step_id)
    if not (has(user, "tasks.assign") and in_scope(db, user, step)):
        raise HTTPException(403, "You may not change tasks for this process/department")
    c = step.component
    old = {"priority": c.priority, "delivery_date": str(c.delivery_date) if c.delivery_date else None}
    if priority is not None:
        c.priority = priority
    if set_date:
        c.delivery_date = delivery_date
    new = {"priority": c.priority, "delivery_date": str(c.delivery_date) if c.delivery_date else None}
    if new != old:
        audit(db, user, "task.reschedule", "component_process", step.id, {"old": old, "new": new, "component_id": c.id})
        if step.assigned_user_id:
            notify_users(db, [step.assigned_user_id], "task_rescheduled", "Task updated",
                         f"{step.process.name}: {c.name} - priority {new['priority']}, due {new['delivery_date'] or 'not set'}",
                         {"step_id": step.id})
        emit(db, "task.changed", {"step_id": step.id, "status": step.status}, permission="orders.read")
    db.flush()
    return step
