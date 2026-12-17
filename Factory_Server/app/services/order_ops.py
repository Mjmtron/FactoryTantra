"""v3.1 order-level task management: ONE action for a whole order stage, or for a chosen group of parts, or for one part.

WHOLE ORDER   POST /orders/{id}/stages/{process}/update   {action: start|complete|hold|resume}
SOME PARTS    the same call with part_ids = [...]  (multi-select, e.g. all the bent parts of an order)
ONE PART      the existing per-task endpoints (/tasks/{step}/progress ...) keep working exactly as before

Safeguards (all enforced HERE, on the server - the phone only shows the result):
  * only parts that really have this stage (enabled, not cancelled, requirement 'required') are touched; parts that do not
    need it (e.g. no bending) are reported as skipped and NEVER counted as work
  * completed parts are never overwritten; parts on hold / blocked / in rework are skipped and listed; a part whose previous
    stage is not finished is skipped (dependencies are never bypassed)
  * each part is changed inside its own SAVEPOINT: it is either fully updated or untouched. atomic=true turns any failure into
    "nothing saved" for the whole call
  * every part keeps its own immutable production_logs row (who / when / how many): individual history is preserved
  * ONE consolidated order event + ONE grouped notification + ONE handover per call, whatever the number of parts
  * client_op_id makes the whole call idempotent (a replayed offline request returns the first result and changes nothing)
  * an employee who is eligible for the process and holds production.update_own may start / complete the unassigned parts;
    parts assigned to somebody else are skipped (managers with production.update_any in scope can update them)
"""
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import has
from app.models import Component, ComponentProcess, Order, OrderEvent, Process, Suborder, User
from app.services import handover
from app.services import production as prod
from app.services.workflow import dependency_state

ACTIONS = ("start", "complete", "hold", "resume")
DEFAULT_WHOLE = ("nesting", "laser cutting", "dispatching", "transportation", "transport")
DEFAULT_INDIVIDUAL = ("bending", "buffing", "packaging")


def update_mode(process: Process) -> str:
    """Which mode the app offers FIRST for this process. Both modes are always possible. Configurable per process in
    processes.config.update_mode (whole_order | individual); standard stages have sensible defaults."""
    m = (process.config or {}).get("update_mode")
    if m in ("whole_order", "individual"):
        return m
    n = process.name.strip().lower()
    return "whole_order" if n in DEFAULT_WHOLE else "individual"


def _label(c: Component) -> str:
    return c.drawing_number or c.part_number or c.name


def classify(db: Session, user: User, step: ComponentProcess, action: str) -> tuple[str | None, str]:
    """-> (None, 'ok') when the part can be updated, else (code, human reason) meaning SKIP."""
    st = step.status
    if action in ("start", "complete"):
        if st == "completed":
            return "already_completed", "already completed"
        if st == "on_hold":
            return "on_hold", "on hold"
        if st == "blocked":
            return "blocked", "blocked"
        if st == "rework_required":
            return "rework", "needs rework - update this part individually"
        dep = dependency_state(step)
        if not dep["ok"]:
            return "waiting", f"waiting for the previous stage ({dep['reason']})"
        if action == "start" and step.started_at and st in ("in_progress", "partially_completed"):
            return "already_started", "already started"
        if action == "complete" and step.pending_qty <= 0 and st == "completed":
            return "already_completed", "already completed"
    elif action == "hold":
        if st == "completed":
            return "already_completed", "already completed"
        if st == "on_hold":
            return "already_on_hold", "already on hold"
    elif action == "resume" and st != "on_hold":
        return "not_on_hold", "not on hold"
    return None, "ok"


def _authorise(db: Session, user: User, step: ComponentProcess) -> tuple[str | None, str, bool]:
    """-> (code, reason, needs_claim). code None = allowed."""
    from app.services import assignment as asg
    if has(user, "production.update_any") and prod.in_scope(db, user, step):
        return None, "", False
    if step.assigned_user_id == user.id and has(user, "production.update_own"):
        return None, "", False
    if step.assigned_user_id is None and has(user, "production.update_own") and prod.in_scope(db, user, step) \
            and asg.can_user_work(db, user, step.process_id):
        return None, "", True
    if step.assigned_user_id is not None and step.assigned_user_id != user.id:
        other = db.get(User, step.assigned_user_id)
        return "assigned_to_other", f"assigned to {other.full_name if other else 'another employee'}", False
    return "not_authorised", "you are not eligible for this process", False


def _claim(db: Session, user: User, step: ComponentProcess) -> None:
    from datetime import datetime, timezone
    from app.services import skills as sk
    from app.services.audit import audit
    from app.services import assignment as asg
    e = user.employee
    if e is not None and e.availability in asg.UNASSIGNABLE_STATES:
        raise HTTPException(409, "You are marked as not available")
    if e is not None and asg.open_task_counts(db).get(user.id, 0) >= e.max_active_tasks and \
            not asg.holds_stage(db, user.id, step.component.suborder.order_id, step.process_id):
        raise HTTPException(409, f"You already have the maximum of {e.max_active_tasks} active tasks")
    sk.check_claim(db, step, user)
    step.assigned_user_id = user.id
    step.claimed_at = datetime.now(timezone.utc)
    if step.status == "not_started":
        step.status = "assigned"
    audit(db, user, "task.claim", "component_process", step.id,
          {"assignee": user.id, "process": step.process.name, "component_id": step.component_id, "via": "order_stage_update"})


def _not_in_stage(db: Session, order: Order, process: Process, in_stage: set[int], only: set[int] | None) -> list[dict]:
    out = []
    comps = db.scalars(select(Component).join(Suborder).where(Suborder.order_id == order.id, Component.lifecycle != "cancelled")
                       .order_by(Component.id)).unique().all()
    for c in comps:
        if c.id in in_stage or (only is not None and c.id not in only):
            continue
        st = next((s for s in c.steps if s.process_id == process.id), None)
        why = ("not required for this part" if st is not None and st.requirement in ("not_required", "skipped") or
               st is not None and not st.is_enabled else "this process is not part of the part's workflow")
        out.append({"component_id": c.id, "part": _label(c), "step_id": st.id if st else None, "outcome": "skipped",
                    "code": "not_required", "reason": why})
    return out


def stage_update(db: Session, user: User, order_id: int, process_id: int, action: str, *, part_ids: list[int] | None = None,
                 note: str = "", machine_id: int | None = None, client_op_id: str | None = None, atomic: bool = False,
                 dry_run: bool = False) -> dict:
    if action not in ACTIONS:
        raise HTTPException(422, f"action must be one of {list(ACTIONS)}")
    if not (has(user, "production.update_own") or has(user, "production.update_any")):
        raise HTTPException(403, "You may not record production")
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(404, "Order not found")
    if order.status in ("cancelled", "removed"):
        raise HTTPException(409, f"Order {order.order_number} is {order.status}; nothing can be updated")
    proc = db.get(Process, process_id)
    if proc is None or not proc.is_enabled:
        raise HTTPException(404, "Process not found or disabled")
    if machine_id is not None:
        from app.models import Machine
        if db.get(Machine, machine_id) is None:
            raise HTTPException(422, "Machine not found")
    if action == "hold" and not note.strip():
        raise HTTPException(422, "A reason is required to put parts on hold")
    key = f"wo:{client_op_id}" if client_op_id else None
    if key and not dry_run:
        prior = db.scalar(select(OrderEvent).where(OrderEvent.event_key == key))
        if prior is not None:
            return {**prior.summary, "replayed": True}
    only = None
    if part_ids is not None:
        only = set(part_ids)
        if not only:
            raise HTTPException(422, "part_ids is empty")
        valid = set(db.scalars(select(Component.id).join(Suborder).where(Suborder.order_id == order.id, Component.id.in_(only))))
        if valid != only:
            raise HTTPException(422, f"Part(s) {sorted(only - valid)} do not belong to order {order.order_number}")
    all_steps = handover.stage_steps(db, order.id, process_id)
    ids = [s.id for s in all_steps if only is None or s.component_id in only]
    steps = list(db.scalars(select(ComponentProcess).where(ComponentProcess.id.in_(ids or [0]))
                            .order_by(ComponentProcess.id).with_for_update(of=ComponentProcess)).unique())
    items = _not_in_stage(db, order, proc, {s.component_id for s in all_steps}, only)
    done = {"updated": 0, "skipped": len(items), "failed": 0}
    Batch = handover.Batch
    with Batch(db) as batch:
        for step in steps:
            c = step.component
            row = {"component_id": c.id, "part": _label(c), "step_id": step.id}
            code, why, claim = _authorise(db, user, step)
            if code is None:
                code, why = classify(db, user, step, action)
            if code is not None:
                items.append({**row, "outcome": "skipped", "code": code, "reason": why})
                done["skipped"] += 1
                continue
            if dry_run:
                items.append({**row, "outcome": "would_update", "code": "", "reason": ""})
                done["updated"] += 1
                continue
            mark = len(db.info.get("events", []))
            sp = db.begin_nested()
            try:
                if claim:
                    _claim(db, user, step)
                if action == "start":
                    prod.start_step(db, step.id, user)
                elif action == "complete":
                    if step.pending_qty > 0:
                        prod.update_progress(db, step.id, user, completed=step.pending_qty, note=note, machine_id=machine_id,
                                             client_op_id=f"{client_op_id}:{step.id}" if client_op_id else None)
                    else:
                        prod.mark_completed(db, step.id, user)
                elif action == "hold":
                    prod.hold_step(db, step.id, user, True, note)
                else:
                    prod.hold_step(db, step.id, user, False, note)
                sp.commit()
                items.append({**row, "outcome": "updated", "code": "", "reason": "", "status_after": step.status})
                done["updated"] += 1
            except Exception as e:           # HTTPException (rule broken) or a database error: this part is left untouched
                sp.rollback()
                del db.info.get("events", [])[mark:]
                db.refresh(step)
                msg = e.detail if isinstance(e, HTTPException) and isinstance(e.detail, str) else \
                    (str(e.detail) if isinstance(e, HTTPException) else f"{type(e).__name__}")
                items.append({**row, "outcome": "failed", "code": "error", "reason": msg})
                done["failed"] += 1
        if atomic and done["failed"] and not dry_run:
            raise HTTPException(422, {"message": "Update rejected; nothing was saved", "failed": [i for i in items if i["outcome"] == "failed"]})
        stage_results = batch.finish(user) if not dry_run else []
    st = handover.stage_stats(handover.stage_steps(db, order.id, process_id))
    reasons: dict[str, int] = {}
    for i in items:
        if i["outcome"] == "skipped":
            reasons[i["code"]] = reasons.get(i["code"], 0) + 1
    result = {"order_id": order.id, "order_number": order.order_number, "process_id": proc.id, "process": proc.name,
              "action": action, "whole_order": only is None, "dry_run": dry_run, "replayed": False,
              "updated": done["updated"], "skipped": done["skipped"], "failed": done["failed"], "parts_considered": len(items),
              "skipped_reasons": reasons, "items": items, "stage": st,
              "stage_completed": any(r.get("completed") for r in stage_results),
              "handover": [h for r in stage_results for h in r.get("handover", [])],
              "xp": [r["xp"] for r in stage_results if r.get("xp")]}
    if not dry_run and (done["updated"] or done["failed"] or done["skipped"]):
        handover.log_event(db, order.id, "stage_update", user, proc.id,
                           {k: v for k, v in result.items() if k not in ("items", "xp", "handover")} | {"items": items[:200]},
                           remarks=note, whole_order=only is None, event_key=key)
    return result
