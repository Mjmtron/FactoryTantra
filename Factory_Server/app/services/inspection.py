"""v3.1 inspection records. Append-only: a new inspection is a new row, the newest one is the current status, nothing is overwritten.
Who may inspect: holders of `inspection.record`, or employees eligible (job title / default task / department) for a process
whose config.kind == 'inspection' or which is named 'Inspection'."""
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import has
from app.models import Component, Inspection, Process, User
from app.services import handover
from app.services.audit import audit
from app.services.notify import notify_users, users_with_permission

RESULTS = ("passed", "failed", "rework_required")


def can_inspect(db: Session, user: User) -> bool:
    if has(user, "inspection.record"):
        return True
    from app.services import assignment as asg
    for p in db.scalars(select(Process).where(Process.is_enabled.is_(True))):
        if ((p.config or {}).get("kind") == "inspection" or p.name.strip().lower() == "inspection") and asg.can_user_work(db, user, p.id):
            return True
    return False


def out(i: Inspection, names: dict) -> dict:
    return {"id": i.id, "result": i.result, "inspector_id": i.inspector_id, "inspector": names.get(i.inspector_id),
            "remarks": i.remarks, "rework_instructions": i.rework_instructions, "quantity_checked": i.quantity_checked,
            "at": i.created_at}


def history(db: Session, comp: Component) -> list[dict]:
    rows = list(db.scalars(select(Inspection).where(Inspection.component_id == comp.id).order_by(Inspection.id)))
    names = {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_({r.inspector_id for r in rows if r.inspector_id} or {0})))}
    return [out(r, names) for r in rows]


def current_status(db: Session, comp: Component) -> str:
    from app.services.order_board import inspection_status
    last = db.scalar(select(Inspection.result).where(Inspection.component_id == comp.id).order_by(Inspection.id.desc()).limit(1))
    return inspection_status(last)


def record(db: Session, user: User, comp: Component, result: str, remarks: str = "", rework_instructions: str = "",
           quantity_checked: int | None = None) -> Inspection:
    if not can_inspect(db, user):
        raise HTTPException(403, "You are not authorised to record inspections")
    if result not in RESULTS:
        raise HTTPException(422, f"result must be one of {list(RESULTS)}")
    if result in ("failed", "rework_required") and not (remarks.strip() or rework_instructions.strip()):
        raise HTTPException(422, "Remarks or rework instructions are required when a part fails or needs rework")
    if result == "rework_required" and not rework_instructions.strip():
        raise HTTPException(422, "Rework instructions are required for 'rework_required'")
    if quantity_checked is not None and quantity_checked < 0:
        raise HTTPException(422, "quantity_checked cannot be negative")
    if comp.lifecycle == "cancelled":
        raise HTTPException(409, "This part is cancelled")
    i = Inspection(component_id=comp.id, result=result, inspector_id=user.id, remarks=remarks.strip(),
                   rework_instructions=rework_instructions.strip(), quantity_checked=quantity_checked)
    db.add(i)
    db.flush()
    order = comp.suborder.order
    tag = comp.drawing_number or comp.name
    handover.log_event(db, order.id, "inspection", user, None, {"part": tag, "result": result, "inspection_id": i.id},
                       remarks=rework_instructions or remarks, component_id=comp.id)
    audit(db, user, "inspection.record", "component", comp.id, {"result": result, "inspection_id": i.id})
    if result != "passed":      # urgent: individual notice, never grouped
        sup = [u for u in users_with_permission(db, "tasks.assign") if u != user.id]
        notify_users(db, sup, "inspection_failed" if result == "failed" else "rework_issue",
                     f"INSPECTION {result.replace('_', ' ').upper()}: {tag}",
                     f"Order {order.order_number}. {rework_instructions or remarks}",
                     {"order_id": order.id, "component_id": comp.id, "urgent": True})
    return i
