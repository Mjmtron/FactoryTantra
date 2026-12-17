"""v3.1 order-centred read models: the dashboard board (one card per company order), the order overview with stage progress and
its parts, the employee workspace (orders for my department / assigned to me / ready for my next operation) and the readable
chronological order history. Pure reads."""
from datetime import date
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import (Component, ComponentProcess, Employee, Inspection, Order, OrderEvent, Process, Suborder, User)
from app.services import handover
from app.services.order_ops import update_mode

ACTIVE = ("open", "in_progress")
CLOSED = ("completed", "cancelled")


def stage_view(proc: Process, steps: list[ComponentProcess]) -> dict:
    """One stage of one order: counts only over the parts that REALLY need it."""
    st = handover.stage_stats(steps)
    total, done = st["total"], st["done"]
    if total == 0:
        state, label = "not_required", "Not required"
    elif done == total:
        state, label = "completed", "Completed"
    elif st["on_hold"] and not st["in_progress"] and done == 0:
        state, label = "on_hold", f"On hold ({st['on_hold']})"
    elif done or st["in_progress"]:
        state, label = "in_progress", f"{done}/{total} completed" if done else "In progress"
    else:
        state, label = "pending", "Pending"
    return {"process_id": proc.id, "name": proc.name, "state": state, "label": label, "done": done, "total": total,
            "in_progress": st["in_progress"], "on_hold": st["on_hold"], "rework": st["rework"],
            "update_mode": update_mode(proc)}


def _order_steps(db: Session, order_ids: list[int]) -> dict[int, list[ComponentProcess]]:
    out: dict[int, list[ComponentProcess]] = {}
    if not order_ids:
        return out
    q = (select(ComponentProcess, Suborder.order_id).join(Component, Component.id == ComponentProcess.component_id)
         .join(Suborder, Suborder.id == Component.suborder_id)
         .where(Suborder.order_id.in_(order_ids), ComponentProcess.is_enabled.is_(True), ComponentProcess.status != "cancelled",
                Component.lifecycle != "cancelled"))
    for s, oid in db.execute(q).unique():
        out.setdefault(oid, []).append(s)
    return out


def _card(order: Order, steps: list[ComponentProcess], parts: int, today: date) -> dict:
    by_proc: dict[int, list[ComponentProcess]] = {}
    for s in steps:
        by_proc.setdefault(s.process_id, []).append(s)
    procs = sorted({s.process for s in steps}, key=lambda p: (p.default_sequence, p.id))
    stages = [stage_view(p, by_proc[p.id]) for p in procs]
    done = sum(s["done"] for s in stages)
    total = sum(s["total"] for s in stages)
    cur = next((s for s in stages if s["state"] in ("in_progress", "on_hold", "pending")), None)
    delayed = order.status in ACTIVE and order.expected_delivery is not None and order.expected_delivery < today
    urgent = order.priority <= 1 or delayed
    return {"order_id": order.id, "order_number": order.order_number, "company": order.company.name if order.company else "",
            "delivery_date": order.expected_delivery, "priority": order.priority, "urgent": urgent, "delayed": delayed,
            "status": order.status, "total_parts": parts, "progress_pct": round(100 * done / total, 1) if total else 0.0,
            "current_stage": cur["name"] if cur else ("Completed" if stages and all(s["state"] == "completed" for s in stages) else None),
            "pending_operations": [s["name"] for s in stages if s["state"] in ("pending", "in_progress", "on_hold")],
            "stages": stages}


def board(db: Session, statuses: tuple = ACTIVE, q: str = "", limit: int = 100, offset: int = 0, only_ids: set[int] | None = None) -> list[dict]:
    from app.models import Company
    st = select(Order).join(Company, Company.id == Order.company_id).where(Order.status.in_(statuses))
    if only_ids is not None:
        st = st.where(Order.id.in_(only_ids or {0}))
    needle = q.strip()
    if needle:
        like = f"%{needle}%"
        st = st.where(Order.order_number.ilike(like) | Company.name.ilike(like))
    orders = list(db.scalars(st.order_by(Order.priority, Order.expected_delivery.is_(None), Order.expected_delivery, Order.id)
                             .limit(min(limit, 300)).offset(offset)).unique())
    steps = _order_steps(db, [o.id for o in orders])
    counts: dict[int, int] = {}
    if orders:
        for oid, n in db.execute(select(Suborder.order_id, Component.id).join(Component, Component.suborder_id == Suborder.id)
                                 .where(Suborder.order_id.in_([o.id for o in orders]), Component.lifecycle != "cancelled")):
            counts[oid] = counts.get(oid, 0) + 1
    today = date.today()
    return [_card(o, steps.get(o.id, []), counts.get(o.id, 0), today) for o in orders]


def overview(db: Session, order: Order, process_id: int | None = None, q: str = "", limit: int | None = None) -> dict:
    """`q` (v4.3) filters the parts of THIS order only (the query is always scoped to order.id): every word must match one of
    drawing number, part name, customer part number, description, drawing PDF name, sub-order number, or the item number."""
    steps = _order_steps(db, [order.id]).get(order.id, [])
    all_comps = list(db.scalars(select(Component).join(Suborder).where(Suborder.order_id == order.id).order_by(Suborder.id, Component.id)).unique())
    item_no = {c.id: i for i, c in enumerate(all_comps, 1)}
    comps = [c for c in all_comps if _matches(c, item_no[c.id], q)] if q.strip() else all_comps
    matched = len(comps)
    if limit is not None:
        comps = comps[:limit]
    card = _card(order, steps, sum(1 for c in all_comps if c.lifecycle != "cancelled"), date.today())
    latest = {}
    for i in db.scalars(select(Inspection).where(Inspection.component_id.in_([c.id for c in comps] or [0])).order_by(Inspection.id)):
        latest[i.component_id] = i.result
    parts = []
    for c in comps:
        row = {"component_id": c.id, "item_no": item_no[c.id], "drawing_number": c.drawing_number, "part_number": c.part_number,
               "description": c.description, "pdf_name": c.pdf_name,
               "part": c.drawing_number or c.part_number or c.name, "name": c.name,
               "suborder": c.suborder.suborder_number, "quantity": c.required_qty, "completed_qty": c.completed_qty,
               "material": c.material.name if c.material else None, "thickness_mm": c.thickness_mm,
               "lifecycle": c.lifecycle, "bending_required": c.bending_required,
               "inspection_status": inspection_status(latest.get(c.id)),
               "steps": [{"step_id": s.id, "process_id": s.process_id, "process": s.process.name, "status": s.status,
                          "enabled": s.is_enabled, "requirement": s.requirement, "completed": s.completed_qty,
                          "required": s.effective_required, "assigned_user_id": s.assigned_user_id}
                         for s in sorted(c.steps, key=lambda s: s.sequence)]}
        if process_id is not None:
            sp = next((s for s in c.steps if s.process_id == process_id), None)
            row["stage_status"] = (sp.status if sp and sp.is_enabled and sp.status != "cancelled" else "not_required")
        parts.append(row)
    return {**card, "parts": parts, "matched": matched, "query": q.strip()}


def _matches(c: Component, no: int, q: str) -> bool:
    hay = " ".join([c.drawing_number or "", c.name or "", c.part_number or "", c.description or "", c.pdf_name or "",
                    c.suborder.suborder_number if c.suborder else ""]).lower()
    for w in q.lower().split():
        w = w.lstrip("#")
        if not w:
            continue
        if w.isdigit() and int(w) == no:
            continue                                   # "7" / "#7" = item number 7 (also still matches as text below)
        if w not in hay:
            return False
    return True


def inspection_status(result: str | None) -> str:
    return {"passed": "inspection_passed", "failed": "inspection_failed", "rework_required": "rework_required"}.get(result or "", "pending_inspection")


# ------------------------------------------------------------------------------------------------- employee workspace
def workspace(db: Session, user: User, limit: int = 60) -> dict:
    """Orders relevant to ME: assigned to me, ready for my next operation (stage free for me to take), department orders."""
    from app.services import assignment as asg
    from app.services.workspaces import authorised_process_ids
    mine_ids: set[int] = set()
    ready_ids: set[int] = set()
    dept_ids: set[int] = set()
    eligible = {p for p in db.scalars(select(Process.id).where(Process.is_enabled.is_(True))) if asg.can_user_work(db, user, p)}
    eligible |= authorised_process_ids(db, user)
    q = (select(ComponentProcess).join(Component, Component.id == ComponentProcess.component_id)
         .join(Suborder, Suborder.id == Component.suborder_id).join(Order, Order.id == Suborder.order_id)
         .where(Order.status.in_(ACTIVE), ComponentProcess.is_enabled.is_(True), ComponentProcess.status.notin_(CLOSED),
                Component.lifecycle != "cancelled"))
    from app.services.workflow import dependency_state
    for s in db.scalars(q).unique():
        oid = s.component.suborder.order_id
        if s.assigned_user_id == user.id:
            mine_ids.add(oid)
        if s.process_id in eligible:
            dept_ids.add(oid)
            if s.assigned_user_id is None and dependency_state(s)["ok"]:
                ready_ids.add(oid)
    cards = {c["order_id"]: c for c in board(db, ACTIVE, limit=300, only_ids=mine_ids | ready_ids | dept_ids)}
    mk = lambda ids: [cards[i] for i in sorted(ids, key=lambda i: list(cards).index(i) if i in cards else 10 ** 6) if i in cards][:limit]
    recent_done = list(db.scalars(select(OrderEvent).where(OrderEvent.actor_user_id == user.id, OrderEvent.kind == "stage_completed")
                                  .order_by(OrderEvent.id.desc()).limit(10)))
    return {"assigned_to_me": mk(mine_ids), "ready_for_my_next_operation": mk(ready_ids - mine_ids),
            "my_department": mk(dept_ids - mine_ids - ready_ids),
            "recently_completed": [{"order_id": e.order_id, "process": (e.summary or {}).get("process"), "at": e.created_at} for e in recent_done]}


# ------------------------------------------------------------------------------------------------- readable history
def event_text(e: OrderEvent, names: dict, procs: dict) -> str:
    who = names.get(e.actor_user_id) or "System"
    pr = procs.get(e.process_id, "")
    s = e.summary or {}
    if e.kind == "stage_started":
        return f"{pr} started - {who}"
    if e.kind == "stage_update":
        verb = {"start": "started", "complete": "completed", "hold": "put on hold", "resume": "resumed"}.get(s.get("action"), "updated")
        scope = "entire order" if e.whole_order else "selected parts"
        return f"{pr} {verb} for {scope} - {who} ({s.get('updated', 0)} updated, {s.get('skipped', 0)} skipped, {s.get('failed', 0)} failed)"
    if e.kind == "stage_completed":
        return f"{pr} completed - {who}"
    if e.kind == "handover":
        return f"Order handed over to {s.get('to', pr)}"
    if e.kind == "xp_awarded":
        return f"XP milestone recorded for {pr} (pool {s.get('pool', 0)})"
    if e.kind == "inspection":
        return f"Inspection of {s.get('part', 'part')}: {str(s.get('result', '')).replace('_', ' ')} - {who}"
    if e.kind == "issue":
        return f"Issue in {pr} ({s.get('component', '')}): {s.get('text', '')} - {who}"
    return f"{e.kind.replace('_', ' ')} - {who}"


def timeline(db: Session, order: Order, limit: int = 500) -> list[dict]:
    evs = list(db.scalars(select(OrderEvent).where(OrderEvent.order_id == order.id).order_by(OrderEvent.created_at, OrderEvent.id).limit(limit)))
    names = {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_({e.actor_user_id for e in evs if e.actor_user_id} or {0})))}
    procs = {p.id: p.name for p in db.scalars(select(Process))}
    return [{"id": e.id, "kind": e.kind, "at": e.created_at, "process": procs.get(e.process_id), "process_id": e.process_id,
             "actor": names.get(e.actor_user_id), "whole_order": e.whole_order, "remarks": e.remarks,
             "text": event_text(e, names, procs),
             "summary": {k: v for k, v in (e.summary or {}).items() if k != "items"}} for e in evs]
