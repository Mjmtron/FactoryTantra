"""Role workspaces (CAD / Laser / Bender / Buffer / Packager / Transporter ...). Data-driven: a workspace is the
`processes.workspace` key; who may use it comes from the employee's job titles (primary + extra) -> processes they can do.
A component only has a step in a workspace if its own route includes that process, so e.g. parts that need no bending can
never show up in the bender's pending list."""
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import (Component, ComponentProcess, EmployeeJobTitle, JobTitleProcess, Order, Process, Suborder, User)
from app.services import drawings as dsvc
from app.services.workflow import dependency_state

CLOSED = ("completed", "cancelled")
LABELS = {"cad": "CAD Operator", "laser": "Laser Cutter", "bender": "Bender", "buffer": "Buffer", "packager": "Packager",
          "transporter": "Transporter"}


def _perms(user: User) -> set[str]:
    return {p.code for p in user.role.permissions}


def authorised_process_ids(db: Session, user: User) -> set[int]:
    titles = {t for t in (user.employee.job_title_id if user.employee else None,) if t}
    titles |= set(db.scalars(select(EmployeeJobTitle.job_title_id).where(EmployeeJobTitle.user_id == user.id)))
    if not titles:
        return set()
    return set(db.scalars(select(JobTitleProcess.process_id).where(JobTitleProcess.job_title_id.in_(titles))))


def user_workspaces(db: Session, user: User) -> list[dict]:
    """Workspaces to offer in the switcher. Managers see all configured ones; workers see those their titles allow,
    plus any workspace of a step explicitly assigned to them."""
    procs = db.scalars(select(Process).where(Process.is_enabled.is_(True), Process.workspace != "")).all()
    if _perms(user) & {"tasks.assign", "orders.write", "workflow.configure"}:
        keys = {p.workspace for p in procs}
    else:
        allowed = authorised_process_ids(db, user)
        keys = {p.workspace for p in procs if p.id in allowed}
        keys |= {s.process.workspace for s in db.scalars(select(ComponentProcess).where(
            ComponentProcess.assigned_user_id == user.id, ComponentProcess.is_enabled.is_(True),
            ComponentProcess.status.notin_(CLOSED))) if s.process.workspace}
    out = []
    for k in sorted(keys):
        out.append({"key": k, "label": LABELS.get(k, k.replace("_", " ").title()),
                    "processes": [p.name for p in procs if p.workspace == k]})
    return out


def handover(step: ComponentProcess) -> dict:
    """What this step may work on right now (quantities as numbers, never guessed)."""
    dep = dependency_state(step)
    eff = step.effective_required
    if not step.is_enabled:
        received, avail = 0, 0
    elif not dep["ok"]:
        received, avail = 0, 0
    elif dep["limit"] is not None:
        received = min(dep["limit"], eff)
        avail = max(received - step.completed_qty, 0)
    else:
        received = eff
        avail = max(eff - step.completed_qty, 0)
    return {"received_qty": received, "available_now": avail, "can_start": bool(dep["ok"] and step.is_enabled),
            "blocked_reason": "" if dep["ok"] else dep["reason"], "overridden": bool(step.dependency_override_by)}


def job_out(db: Session, s: ComponentProcess) -> dict:
    c: Component = s.component
    o: Order = c.suborder.order
    h = handover(s)
    ds = dsvc.drawing_state(db, c)
    return {"step_id": s.id, "process": s.process.name, "status": s.status, "assigned_user_id": s.assigned_user_id,
            "machine_id": s.machine_id,
            "component": {"id": c.id, "name": c.name, "part_number": c.part_number, "drawing_number": c.drawing_number,
                          "revision": c.drawing_revision, "material": c.material.name if c.material else None,
                          "thickness_mm": c.thickness_mm, "length_mm": c.length_mm, "width_mm": c.width_mm,
                          "sheet_length_mm": c.sheet_length_mm, "sheet_width_mm": c.sheet_width_mm,
                          "instructions": c.description},
            "order": {"id": o.id, "order_number": o.order_number, "company": o.company.name if o.company else "",
                      "delivery_date": c.delivery_date or o.expected_delivery, "priority": c.priority or o.priority},
            "qty": {"required": s.effective_required, "received": h["received_qty"], "completed": s.completed_qty,
                    "rejected": s.rejected_qty, "rework": s.rework_qty, "available_now": h["available_now"],
                    "pending": s.pending_qty},
            "can_start": h["can_start"], "blocked_reason": h["blocked_reason"],
            "drawing": {"state": ds["state"], "message": ds["message"], "drawing_number": ds.get("drawing_number", ""),
                        "revision": ds.get("revision", ""), "pages": ds.get("pages", 0)}}


def workspace_jobs(db: Session, user: User, key: str) -> list[dict]:
    q = (select(ComponentProcess).join(Process, Process.id == ComponentProcess.process_id)
         .join(Component, Component.id == ComponentProcess.component_id).join(Suborder, Suborder.id == Component.suborder_id)
         .join(Order, Order.id == Suborder.order_id)
         .where(Process.workspace == key, ComponentProcess.is_enabled.is_(True),
                ComponentProcess.status.notin_(CLOSED), Order.status.notin_(("cancelled", "removed", "completed"))))
    steps = db.scalars(q).unique().all()
    manager = bool(_perms(user) & {"tasks.assign", "orders.write", "workflow.configure"})
    allowed = authorised_process_ids(db, user)
    rows = []
    for s in steps:
        mine = s.assigned_user_id == user.id
        claimable = s.assigned_user_id is None and s.process_id in allowed
        if manager or mine or claimable:
            rows.append(job_out(db, s))
    rows.sort(key=lambda r: (not r["can_start"], r["order"]["priority"] or 9, str(r["order"]["delivery_date"] or "9999")))
    return rows
