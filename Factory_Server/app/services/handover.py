"""v3.1 automatic workflow handover, order stage tracking and the readable order history.

A STAGE is one process of one order: all enabled, non-cancelled parts' steps of that process.
  * first work on a stage        -> order event "stage_started" (who, when, remarks)            [once per stage]
  * part completed               -> grouped progress notice "15/20 eligible parts completed"      [updated in place]
  * last part completed          -> "stage_completed" event, ONE consolidated completion notice, order-based XP,
                                    and the HANDOVER: the next required stage (bending is skipped when no part needs it)
                                    is announced to the employees who may do it, with everything the previous stage knew.
Nothing here decides who is ELIGIBLE: that stays in services/assignment.py (job title -> default task -> department, skill gates,
availability, automatic-assignment switch, maximum active tasks). Handover never assigns to an ineligible person and never
bypasses a workflow dependency; it only informs, and (when the owner's automatic-assignment switch is ON) asks the existing
planner to give the whole stage to ONE employee.
Every function is idempotent (event keys), so retries, offline replays and re-completions cannot duplicate events, XP or notices.
"""
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import (Component, ComponentDrawing, ComponentProcess, Order, OrderEvent, Process, ProductionLog, Suborder, User)
from app.services.notify import notify_grouped, notify_users, users_with_permission
from app.services.workflow import enabled_steps

DONE = "completed"
HELD = ("on_hold", "blocked")


def _local(dt: datetime | None) -> str:
    return dt.astimezone().strftime("%I:%M %p").lstrip("0") if dt else "-"


def _date(d) -> str:
    return d.strftime("%d %b %Y") if d else "not set"


# ------------------------------------------------------------------------------------------------- stage lookup
def stage_steps(db: Session, order_id: int, process_id: int) -> list[ComponentProcess]:
    q = (select(ComponentProcess).join(Component, Component.id == ComponentProcess.component_id)
         .join(Suborder, Suborder.id == Component.suborder_id)
         .where(Suborder.order_id == order_id, ComponentProcess.process_id == process_id, ComponentProcess.is_enabled.is_(True),
                ComponentProcess.status != "cancelled", Component.lifecycle != "cancelled")
         .order_by(Component.id))
    return list(db.scalars(q).unique())


def stage_stats(steps: list[ComponentProcess]) -> dict:
    return {"total": len(steps), "done": sum(1 for s in steps if s.status == DONE),
            "in_progress": sum(1 for s in steps if s.status in ("in_progress", "partially_completed")),
            "on_hold": sum(1 for s in steps if s.status in HELD), "rework": sum(1 for s in steps if s.status == "rework_required"),
            "not_started": sum(1 for s in steps if s.status in ("not_started", "assigned"))}


def log_event(db: Session, order_id: int, kind: str, actor: User | None, process_id: int | None = None, summary: dict | None = None,
              remarks: str = "", whole_order: bool = False, event_key: str | None = None, component_id: int | None = None):
    """Append one history line. With an event_key the call is idempotent: a second call returns None and changes nothing."""
    if event_key and db.scalar(select(OrderEvent.id).where(OrderEvent.event_key == event_key)):
        return None
    ev = OrderEvent(order_id=order_id, process_id=process_id, component_id=component_id, kind=kind,
                    actor_user_id=actor.id if actor else None, whole_order=whole_order, summary=summary or {},
                    remarks=(remarks or "").strip(), event_key=event_key)
    db.add(ev)
    db.flush()
    return ev


def _order_of(step: ComponentProcess) -> Order:
    return step.component.suborder.order


def _title(order: Order, text: str) -> str:
    return f"{(order.company.name if order.company else '').upper()} - {text}"[:200]


# ------------------------------------------------------------------------------------------------- hooks
def on_step_started(db: Session, step: ComponentProcess, user: User | None, remarks: str = "") -> None:
    """First work on a stage of an order is remembered once (who started, when, remarks)."""
    order = _order_of(step)
    log_event(db, order.id, "stage_started", user, step.process_id, {"process": step.process.name},
              remarks=remarks, event_key=f"stagestart:{order.id}:{step.process_id}")


def after_step_completed(db: Session, step: ComponentProcess, user: User | None) -> None:
    """Called when a step becomes completed. Inside a whole-order / multi-part batch the check is only queued: the batch
    runs it once at its end, so the batch yields ONE notice and ONE handover instead of one per part."""
    order = _order_of(step)
    pend = db.info.get("stage_checks")
    if pend is not None:
        pend.add((order.id, step.process_id))
        return
    check_stage(db, order, step.process, user)


def after_workflow_change(db: Session, step: ComponentProcess, user: User | None) -> None:
    """Cancelling / skipping a part's step can complete the stage (the remaining parts were already done)."""
    order = _order_of(step)
    steps = stage_steps(db, order.id, step.process_id)
    if steps and any(s.status == DONE for s in steps):
        check_stage(db, order, step.process, user)


class Batch:
    """with Batch(db) as b: ...many part updates... ; b.finish(user) runs each affected stage check exactly once."""
    def __init__(self, db: Session):
        self.db = db
        self.prev = None

    def __enter__(self):
        self.prev = self.db.info.get("stage_checks")
        self.db.info["stage_checks"] = set()
        return self

    def __exit__(self, *exc):
        if self.prev is None:
            self.db.info.pop("stage_checks", None)
        else:
            self.db.info["stage_checks"] = self.prev
        return False

    def finish(self, user: User | None, extra: set | None = None) -> list[dict]:
        out = []
        queued = self.db.info.get("stage_checks")
        pend = set(queued or set())
        if queued is not None:
            queued.clear()
        for oid, pid in sorted(pend | (extra or set())):
            order, proc = self.db.get(Order, oid), self.db.get(Process, pid)
            if order and proc:
                out.append(check_stage(self.db, order, proc, user))
        return out


# ------------------------------------------------------------------------------------------------- the stage check
def check_stage(db: Session, order: Order, process: Process, actor: User | None) -> dict:
    steps = stage_steps(db, order.id, process.id)
    st = stage_stats(steps)
    res = {"order_id": order.id, "process_id": process.id, **st, "completed": False, "handover": []}
    if not steps or st["done"] == 0:
        return res
    supervisors = [u for u in users_with_permission(db, "tasks.assign") if not actor or u != actor.id]
    gk = f"order:{order.id}:stage:{process.id}"
    payload = {"order_id": order.id, "order_number": order.order_number, "process_id": process.id, "process": process.name,
               "done": st["done"], "total": st["total"]}
    if st["done"] < st["total"]:
        notify_grouped(db, supervisors, "stage_progress", _title(order, f"{process.name.upper()} PROGRESS"),
                       f"Order {order.order_number}. {st['done']}/{st['total']} eligible parts completed. "
                       f"{st['total'] - st['done']} part(s) pending.", payload, group_key=gk)
        return res
    # ---- every eligible part has finished this stage
    ev = log_event(db, order.id, "stage_completed", actor, process.id, {"process": process.name, "parts": st["total"],
                                                                          **_previous_info(db, order, process, steps)},
                   remarks=_stage_remarks(db, order, process, steps), event_key=f"stagedone:{order.id}:{process.id}")
    if ev is None:               # already announced once: reopening / re-completing must not repeat anything
        return res
    res["completed"] = True
    notify_grouped(db, supervisors, "task_completed", _title(order, f"{process.name.upper()} COMPLETED"),
                   f"Order {order.order_number}. All {st['total']} eligible parts have completed {process.name}.", payload,
                   group_key=gk, event_key=f"stagedone:{order.id}:{process.id}")
    from app.services import order_xp
    res["xp"] = order_xp.award_stage(db, order, process, st["total"], actor)
    res["handover"] = hand_over(db, order, process, steps, actor)
    return res


# ------------------------------------------------------------------------------------------------- context
def _previous_info(db: Session, order: Order, process: Process, steps: list[ComponentProcess]) -> dict:
    started = min((s.started_at for s in steps if s.started_at), default=None)
    finished = max((s.completed_at for s in steps if s.completed_at), default=None)
    first = db.scalar(select(OrderEvent).where(OrderEvent.event_key == f"stagestart:{order.id}:{process.id}"))
    ids = [s.id for s in steps]
    worker_ids = list(dict.fromkeys(db.scalars(select(ProductionLog.user_id).where(
        ProductionLog.component_process_id.in_(ids), ProductionLog.completed_delta > 0,
        ProductionLog.id.not_in(__import__('app.services.corrections', fromlist=['x']).undone_log_ids())).order_by(ProductionLog.id)))) if ids else []
    names = [u.full_name for u in db.scalars(select(User).where(User.id.in_(worker_ids or [0])))]
    return {"started_at": started.isoformat() if started else None, "completed_at": finished.isoformat() if finished else None,
            "started_by": first.actor_user_id if first else None, "completed_by_ids": worker_ids, "completed_by": names}


def _stage_remarks(db: Session, order: Order, process: Process, steps: list[ComponentProcess]) -> str:
    lines = [e.remarks for e in db.scalars(select(OrderEvent).where(
        OrderEvent.order_id == order.id, OrderEvent.process_id == process.id,
        OrderEvent.kind.in_(("stage_started", "stage_update"))).order_by(OrderEvent.id)) if e.remarks]
    for s in steps:
        for ln in (s.notes or "").splitlines():
            ln = ln.strip()
            if ln.startswith("[") and "] " in ln:       # "[2026-11-23 10:30 username] text" -> "text"
                ln = ln.split("] ", 1)[1].strip()
            if ln:
                lines.append(f"{s.component.drawing_number or s.component.name}: {ln}")
    seen, out = set(), []
    for ln in lines:
        if ln not in seen:
            seen.add(ln)
            out.append(ln)
    return "\n".join(out[:12])


def _unresolved(steps: list[ComponentProcess]) -> list[str]:
    out = []
    for s in steps:
        c = s.component
        tag = c.drawing_number or c.name
        if s.rework_qty > 0:
            out.append(f"{tag}: {s.rework_qty} piece(s) need rework")
        if s.rejected_qty > 0:
            out.append(f"{tag}: {s.rejected_qty} piece(s) rejected")
        if s.status in HELD:
            out.append(f"{tag}: {s.status.replace('_', ' ')}")
    return out[:15]


def build_context(db: Session, order: Order, process: Process, steps: list[ComponentProcess], next_steps: list[ComponentProcess]) -> dict:
    """Everything the next employee needs without phoning the previous one."""
    prev = _previous_info(db, order, process, steps)
    comps = [s.component for s in next_steps] or [s.component for s in steps]
    mats: dict[str, int] = {}
    sheets: dict[str, int] = {}
    for c in comps:
        key = f"{c.material.name if c.material else 'material not set'} {c.thickness_mm.normalize() if c.thickness_mm else ''} mm".replace("  ", " ").strip()
        mats[key] = mats.get(key, 0) + 1
        if c.sheet_length_mm and c.sheet_width_mm:
            k = f"{c.sheet_length_mm.normalize():f} x {c.sheet_width_mm.normalize():f} mm"
            sheets[k] = sheets.get(k, 0) + 1
    cids = [c.id for c in comps]
    linked = set(db.scalars(select(ComponentDrawing.component_id).where(ComponentDrawing.component_id.in_(cids or [0]),
                                                                        ComponentDrawing.is_active))) if cids else set()
    ev_first = db.scalar(select(OrderEvent).where(OrderEvent.event_key == f"stagestart:{order.id}:{process.id}"))
    starter = db.get(User, ev_first.actor_user_id) if ev_first and ev_first.actor_user_id else None
    return {"company": order.company.name if order.company else "", "order_number": order.order_number,
            "delivery_date": order.expected_delivery.isoformat() if order.expected_delivery else None,
            "previous": {"process": process.name, **prev, "started_by_name": starter.full_name if starter else None},
            "parts": len(comps), "materials": mats, "sheets": sheets,
            "drawings": {"numbers": [c.drawing_number for c in comps if c.drawing_number][:20],
                         "linked": sum(1 for c in comps if c.id in linked), "total": len(comps)},
            "remarks": _stage_remarks(db, order, process, steps), "pending_issues": _unresolved(steps)}


def render_body(ctx: dict, next_name: str) -> str:
    p = ctx["previous"]
    by = ", ".join(p.get("completed_by") or []) or "-"
    lines = [f"Company: {ctx['company']}", f"Order: {ctx['order_number']}",
             f"Delivery Date: {_date_from_iso(ctx['delivery_date'])}", f"Previous operation: {p['process']}",
             f"- Started: {_iso_time(p.get('started_at'))}", f"- Completed: {_iso_time(p.get('completed_at'))}", f"- Completed by: {by}"]
    if ctx["materials"]:
        lines.append("Material: " + "; ".join(f"{k} ({n} part{'s' if n != 1 else ''})" for k, n in ctx["materials"].items()))
    if ctx["sheets"]:
        lines.append("Sheet requirements: " + "; ".join(f"{k} ({n})" for k, n in ctx["sheets"].items()))
    d = ctx["drawings"]
    lines.append(f"Drawings: {d['linked']}/{d['total']} linked" + (f" - {', '.join(d['numbers'][:8])}{' ...' if len(d['numbers']) > 8 else ''}" if d["numbers"] else ""))
    if ctx["remarks"]:
        lines.append("Previous remarks:\n" + ctx["remarks"])
    if ctx["pending_issues"]:
        lines.append("Pending issues:\n" + "\n".join(f"- {x}" for x in ctx["pending_issues"]))
    return "\n".join(lines)


def _iso_time(iso: str | None) -> str:
    return _local(datetime.fromisoformat(iso)) if iso else "-"


def _date_from_iso(iso: str | None) -> str:
    return _date(datetime.fromisoformat(iso)) if iso else "not set"


# ------------------------------------------------------------------------------------------------- handover
def next_stage_groups(steps: list[ComponentProcess]) -> dict[int, list[ComponentProcess]]:
    """For every part the NEXT required step after this stage (the workflow engine already skips disabled / not-required
    ones, so a part with no bending goes straight from laser cutting to buffing). Grouped by the next process."""
    groups: dict[int, list[ComponentProcess]] = {}
    for s in steps:
        nxt = next((x for x in enabled_steps(s.component) if x.sequence > s.sequence and x.status != "cancelled"), None)
        if nxt is not None and nxt.status != DONE:
            groups.setdefault(nxt.process_id, []).append(nxt)
    return groups


def _recipients(db: Session, order: Order, nproc: Process, nsteps: list[ComponentProcess], actor: User | None) -> tuple[list[int], str]:
    from app.services import assignment as asg
    open_counts = asg.open_task_counts(db)
    assigned = {s.assigned_user_id for s in nsteps if s.assigned_user_id}
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(assigned or {0}), User.is_active.is_(True))).unique()}
    ok = [uid for uid, u in users.items() if (u.employee is None or u.employee.availability not in asg.UNASSIGNABLE_STATES)]
    if ok:
        return ok, "assigned"
    if any(s.assigned_user_id is None for s in nsteps) or assigned:
        pool = []
        for u in asg.eligible_users(db, nproc.id):
            e = u.employee
            if e and (not e.auto_assign_enabled or e.availability in asg.UNASSIGNABLE_STATES or open_counts.get(u.id, 0) >= e.max_active_tasks):
                continue
            pool.append(u.id)
        if pool:
            return pool, "eligible"
    return [], "none"


def hand_over(db: Session, order: Order, process: Process, steps: list[ComponentProcess], actor: User | None) -> list[dict]:
    from app.services import assignment as asg
    from app.services.settings import auto_assign_enabled
    results = []
    for npid, nsteps in next_stage_groups(steps).items():
        nproc = db.get(Process, npid)
        from app.services import order_claims
        claimed = order_claims.claimants(db, order.id, npid)                  # v4.3: people who reserved this upcoming stage
        if auto_assign_enabled(db) and actor is not None:
            todo = [s for s in nsteps if s.assigned_user_id is None]
            if todo:
                lead = next((u for u in claimed if not u.is_non_floor and u.employee and u.employee.availability not in asg.UNASSIGNABLE_STATES
                             and asg.open_task_counts(db).get(u.id, 0) < u.employee.max_active_tasks), None)
                if lead is not None:                    # the first eligible claimant gets the whole stage (shared work rules still apply)
                    from app.services import production as prod
                    for s in todo:
                        prod.assign_unchecked(db, s, lead.id, None, actor, auto=True)
                else:
                    asg.auto_assign(db, actor, todo)    # whole stage goes to ONE employee (see assignment.plan_assignments)
        rec, how = _recipients(db, order, nproc, nsteps, actor)
        rec = list(dict.fromkeys([u.id for u in claimed] + rec))            # claimants are told first, once
        ctx = build_context(db, order, process, steps, nsteps)
        title = _title(order, f"NEW ORDER READY FOR {nproc.name.upper()}")
        body = render_body(ctx, nproc.name)
        payload = {"order_id": order.id, "process_id": npid, "process": nproc.name, "from_process_id": process.id,
                   "context": ctx, "step_ids": [s.id for s in nsteps][:200]}
        sent = 0
        for uid in rec:
            sent += notify_grouped(db, [uid], "order_handover", title, body, payload, group_key=f"order:{order.id}:stage:{npid}:ready",
                                   event_key=f"handover:{order.id}:{process.id}:{npid}:{uid}")
        if not rec:
            sup = [u for u in users_with_permission(db, "tasks.assign") if not actor or u != actor.id]
            notify_grouped(db, sup, "handover_unstaffed", _title(order, f"{nproc.name.upper()} HAS NO AVAILABLE EMPLOYEE"),
                           f"Order {order.order_number} is ready for {nproc.name} but nobody eligible is available "
                           "(check job titles, leave, automatic assignment and maximum active tasks).",
                           {"order_id": order.id, "process_id": npid}, group_key=f"order:{order.id}:stage:{npid}:unstaffed",
                           event_key=f"unstaffed:{order.id}:{process.id}:{npid}")
        log_event(db, order.id, "handover", actor, npid,
                  {"from": process.name, "to": nproc.name, "parts": len(nsteps), "recipients": rec, "how": how},
                  event_key=f"handover:{order.id}:{process.id}:{npid}")
        results.append({"to_process_id": npid, "to": nproc.name, "parts": len(nsteps), "recipients": rec, "how": how, "notified": sent})
    return results


# ------------------------------------------------------------------------------------------------- individual issues
def notify_issue(db: Session, step: ComponentProcess, user: User, kind: str, text: str) -> None:
    """Rework / blocked / rejected parts stay INDIVIDUAL notices (never folded into a grouped one) and are logged in the history."""
    order = _order_of(step)
    c = step.component
    sup = [u for u in users_with_permission(db, "tasks.assign") if u != user.id]
    notify_users(db, sup, kind, _title(order, f"ISSUE: {step.process.name.upper()}"),
                 f"Order {order.order_number} - {c.drawing_number or c.name}: {text}",
                 {"order_id": order.id, "component_id": c.id, "step_id": step.id, "urgent": True})
    log_event(db, order.id, "issue", user, step.process_id, {"component": c.drawing_number or c.name, "text": text},
              remarks=text, component_id=c.id)
