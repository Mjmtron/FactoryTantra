"""v4.3 upcoming-order claiming.

An employee reserves a STAGE of a whole ORDER (e.g. "Bending of order 1042") BEFORE the previous stage hands it over. Claims are:
  * order level - never per part; the parts of the order stage stay managed by the normal production workflow;
  * non-binding on the workflow - a claim never starts, assigns or locks anything by itself; when the stage becomes ready the
    claimants are notified first and, if the owner's automatic assignment is on, the first eligible claimant gets the stage;
  * shared-work friendly - several people of the department may claim the same order (each once), everybody sees who did;
  * under admin control - anybody with tasks.assign can release any claim; department/job-title eligibility is untouched."""
from datetime import date
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models import (Component, ComponentProcess, DepartmentProcess, Department, EmployeeTaskPreference, Order, OrderClaim,
                        Process, Suborder, User)
from app.services import assignment as asg
from app.services.audit import audit
from app.services.workflow import dependency_state

ACTIVE = ("open", "in_progress")
CLOSED = ("completed", "cancelled")


def _stage_steps(db: Session, order_id: int, process_id: int) -> list[ComponentProcess]:
    q = (select(ComponentProcess).join(Component, Component.id == ComponentProcess.component_id)
         .join(Suborder, Suborder.id == Component.suborder_id)
         .where(Suborder.order_id == order_id, ComponentProcess.process_id == process_id, ComponentProcess.is_enabled.is_(True),
                ComponentProcess.status.notin_(CLOSED), Component.lifecycle != "cancelled"))
    return list(db.scalars(q).unique())


def _is_upcoming(steps: list[ComponentProcess]) -> tuple[bool, str]:
    """Upcoming = there is open work, nothing has been started, and the previous stage has not released it yet."""
    steps = [s for s in steps if s.pending_qty > 0]
    if not steps:
        return False, ""
    if any(s.completed_qty > 0 or s.status not in ("not_started", "assigned") for s in steps):
        return False, ""
    states = [dependency_state(s) for s in steps]
    if any(d["ok"] for d in states):
        return False, ""                       # already ready: start it from My Work instead of reserving it
    return True, next((d["reason"] for d in states if d["reason"]), "")


def _claimers(db: Session, order_id: int, process_id: int) -> list[dict]:
    rows = db.execute(select(OrderClaim, User).join(User, User.id == OrderClaim.user_id)
                      .where(OrderClaim.order_id == order_id, OrderClaim.process_id == process_id, OrderClaim.status == "active")
                      .order_by(OrderClaim.id)).all()
    return [{"claim_id": c.id, "user_id": u.id, "name": u.full_name, "since": c.created_at} for c, u in rows]


def claimants(db: Session, order_id: int, process_id: int) -> list[User]:
    return list(db.scalars(select(User).join(OrderClaim, OrderClaim.user_id == User.id)
                           .where(OrderClaim.order_id == order_id, OrderClaim.process_id == process_id,
                                  OrderClaim.status == "active", User.is_active.is_(True)).order_by(OrderClaim.id)).unique())


def _my_process_ids(db: Session, user: User) -> list[int]:
    from app.services.workspaces import authorised_process_ids
    elig = {p for p in db.scalars(select(Process.id).where(Process.is_enabled.is_(True))) if asg.can_user_work(db, user, p)}
    elig |= authorised_process_ids(db, user)
    prefs = {r.process_id: r.level for r in db.scalars(select(EmployeeTaskPreference).where(EmployeeTaskPreference.user_id == user.id))}
    if prefs:                                   # configured preferences narrow the list (primary first, then secondary)
        elig = {p for p in elig if p in prefs}
    return sorted(elig, key=lambda p: ({"primary": 0, "secondary": 1}.get(prefs.get(p), 2), p))


def upcoming(db: Session, user: User) -> list[dict]:
    if user.is_non_floor:
        return []
    procs = {p.id: p for p in db.scalars(select(Process).where(Process.id.in_(_my_process_ids(db, user) or [0])))}
    order_rank = {pid: i for i, pid in enumerate(_my_process_ids(db, user))}
    depts: dict[int, list[str]] = {}
    for pid, name in db.execute(select(DepartmentProcess.process_id, Department.name).join(Department, Department.id == DepartmentProcess.department_id)
                                .where(Department.is_active.is_(True))):
        depts.setdefault(pid, []).append(name)
    out = []
    for o in db.scalars(select(Order).where(Order.status.in_(ACTIVE))):
        for pid, proc in procs.items():
            steps = _stage_steps(db, o.id, pid)
            ok, why = _is_upcoming(steps)
            if not ok:
                continue
            claimers = _claimers(db, o.id, pid)
            out.append({"order_id": o.id, "order_number": o.order_number, "company": o.company.name if o.company else "",
                        "delivery_date": o.expected_delivery, "priority": o.priority, "process_id": pid, "stage": proc.name,
                        "departments": sorted(depts.get(pid, [])), "parts": len(steps),
                        "pending_pieces": sum(s.pending_qty for s in steps), "waiting_for": why,
                        "claimed_by": claimers, "claimed_by_me": any(c["user_id"] == user.id for c in claimers)})
    out.sort(key=lambda r: (r["priority"], r["delivery_date"] is None, r["delivery_date"] or date.max, order_rank.get(r["process_id"], 9), r["order_id"]))
    return out


def claim(db: Session, user: User, order_id: int, process_id: int | None = None) -> dict:
    if user.is_non_floor:
        raise HTTPException(403, "Your account does not take part in production")
    db.scalar(select(User.id).where(User.id == user.id).with_for_update(of=User))        # serialise this person's own claims
    order = db.scalar(select(Order).where(Order.id == order_id).with_for_update(of=Order))          # and claims on this order
    if order is None:
        raise HTTPException(404, "Order not found")
    if order.status not in ACTIVE:
        raise HTTPException(409, "This order is not active")
    mine = _my_process_ids(db, user)
    if process_id is None:
        cands = [p for p in mine if _is_upcoming(_stage_steps(db, order_id, p))[0]]
        if len(cands) != 1:
            raise HTTPException(422 if cands else 409, "Choose which stage to claim" if cands else "Nothing in this order is open for you to claim")
        process_id = cands[0]
    if process_id not in mine:
        raise HTTPException(403, "You are not eligible for this stage (ask an administrator to link your job title or department)")
    e = user.employee
    if e is None or e.availability in asg.CLAIM_BLOCKED_STATES:
        raise HTTPException(409, "Your availability is set to " + (e.availability.replace("_", " ") if e else "unavailable") + " - change it before claiming")
    steps = _stage_steps(db, order_id, process_id)
    ok, _ = _is_upcoming(steps)
    if not ok:
        raise HTTPException(409, "This stage is not an upcoming one: it has no open work, is already ready or already started")
    existing = db.scalar(select(OrderClaim).where(OrderClaim.order_id == order_id, OrderClaim.process_id == process_id,
                                                  OrderClaim.user_id == user.id, OrderClaim.status == "active"))
    if existing:
        return _out(db, existing)                                                          # duplicate claim = same claim (idempotent)
    active = db.scalar(select(func.count()).select_from(OrderClaim).join(Order, Order.id == OrderClaim.order_id)
                       .where(OrderClaim.user_id == user.id, OrderClaim.status == "active", Order.status.in_(ACTIVE)))
    if active >= e.max_active_tasks:
        raise HTTPException(409, f"You already hold {active} claimed orders (your maximum is {e.max_active_tasks})")
    c = OrderClaim(order_id=order_id, process_id=process_id, user_id=user.id)
    db.add(c)
    db.flush()
    audit(db, user, "order.claim", "order", order_id, {"process_id": process_id, "claim_id": c.id})
    return _out(db, c)


def release(db: Session, actor: User, claim_id: int) -> dict:
    from app.api.deps import has
    c = db.get(OrderClaim, claim_id)
    if c is None:
        raise HTTPException(404, "Claim not found")
    if c.user_id != actor.id and not has(actor, "tasks.assign"):
        raise HTTPException(403, "Only the person who claimed it or an administrator can release a claim")
    if c.status == "active":
        c.status, c.released_at, c.released_by = "released", func.now(), actor.id
        audit(db, actor, "order.claim_release", "order", c.order_id, {"process_id": c.process_id, "claim_id": c.id, "claimed_by": c.user_id})
    db.flush()
    return {"claim_id": c.id, "status": "released"}


def _out(db: Session, c: OrderClaim) -> dict:
    return {"claim_id": c.id, "order_id": c.order_id, "process_id": c.process_id, "status": c.status,
            "claimed_by": _claimers(db, c.order_id, c.process_id)}


def for_order(db: Session, order_id: int) -> list[dict]:
    pids = sorted({r for r in db.scalars(select(OrderClaim.process_id).where(OrderClaim.order_id == order_id, OrderClaim.status == "active"))})
    names = {p.id: p.name for p in db.scalars(select(Process).where(Process.id.in_(pids or [0])))}
    return [{"process_id": p, "stage": names.get(p), "claimed_by": _claimers(db, order_id, p)} for p in pids]
