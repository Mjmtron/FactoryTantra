"""v2.1 employee task preferences + availability, and the audit-history read API."""
from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import current_user, has, require
from app.api.users import _guard_rank
from app.core.permissions import NON_FLOOR_ROLES
from app.core.db import get_db
from app.models import AuditLog, Employee, EmployeeTaskPreference, Process, User
from app.schemas.auth import AvailabilityIn, PreferencesIn
from app.services.audit import audit
from app.services.events import emit

router = APIRouter(tags=["employees"])
SELF_AVAILABILITY = ("available", "working", "on_break", "unavailable")  # On Leave is set by an administrator


def _prefs_out(db: Session, u: User) -> dict:
    e = u.employee
    rows = list(db.scalars(select(EmployeeTaskPreference).where(EmployeeTaskPreference.user_id == u.id)))
    names = {p.id: p.name for p in db.scalars(select(Process))}
    pick = lambda lvl: next((r.process_id for r in rows if r.level == lvl), None)
    return {"user_id": u.id, "primary_process_id": pick("primary"), "primary": names.get(pick("primary")),
            "secondary_process_id": pick("secondary"), "secondary": names.get(pick("secondary")),
            "other_process_ids": sorted(r.process_id for r in rows if r.level == "other"),
            "other": sorted(names[r.process_id] for r in rows if r.level == "other"),
            "preferred_workstation": e.workstation if e else "",
            "auto_assign_enabled": e.auto_assign_enabled if e else True,
            "max_active_tasks": e.max_active_tasks if e else 5,
            "availability": e.availability if e else "available"}


def _target(db: Session, uid: int) -> User:
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "User not found")
    return u


@router.get("/users/{uid}/preferences")
def get_preferences(uid: int, db: Session = Depends(get_db, scope="function"), actor: User = Depends(current_user)):
    if uid != actor.id and not has(actor, "employees.read"):
        raise HTTPException(403, "Missing permission: employees.read")
    u = _target(db, uid)
    out = _prefs_out(db, u)
    out["applicable"] = u.role.name not in NON_FLOOR_ROLES
    if not out["applicable"]:   # never report preferences for roles that cannot have them
        out.update(primary_process_id=None, primary=None, secondary_process_id=None, secondary=None,
                   other_process_ids=[], other=[], auto_assign_enabled=False, max_active_tasks=0)
    return out


@router.put("/users/{uid}/preferences")
def put_preferences(uid: int, body: PreferencesIn, db: Session = Depends(get_db, scope="function"),
                    actor: User = Depends(require("employees.write"))):
    u = _target(db, uid)
    _guard_rank(actor, u.role.rank)
    if u.role.name in NON_FLOOR_ROLES:   # V4.0: owners/developers are not production employees
        raise HTTPException(422, f"The {u.role.name} role has no task preferences: it is excluded from production task "
                                 "assignment and automatic assignment. Preferences exist only for employee accounts.")
    chosen = ([("primary", body.primary_process_id)] if body.primary_process_id else []) + \
             ([("secondary", body.secondary_process_id)] if body.secondary_process_id else []) + \
             [("other", pid) for pid in body.other_process_ids]
    ids = [pid for _, pid in chosen]
    if len(ids) != len(set(ids)):
        raise HTTPException(422, "A process can appear only once among primary, secondary and other tasks")
    valid = {p.id for p in db.scalars(select(Process).where(Process.id.in_(ids), Process.is_enabled.is_(True)))} if ids else set()
    if set(ids) - valid:
        raise HTTPException(422, f"Unknown or disabled process id(s): {sorted(set(ids) - valid)}")
    for r in db.scalars(select(EmployeeTaskPreference).where(EmployeeTaskPreference.user_id == uid)):
        db.delete(r)
    db.flush()
    for lvl, pid in chosen:
        db.add(EmployeeTaskPreference(user_id=uid, process_id=pid, level=lvl))
    e = u.employee or Employee(user_id=uid)
    u.employee = e
    if body.preferred_workstation is not None:
        e.workstation = body.preferred_workstation
    if body.auto_assign_enabled is not None:
        e.auto_assign_enabled = body.auto_assign_enabled
    if body.max_active_tasks is not None:
        e.max_active_tasks = body.max_active_tasks
    audit(db, actor, "employee.preferences", "user", uid, body.model_dump())
    db.flush()
    db.refresh(e)
    from app.services.assignment import maybe_assign_pending
    maybe_assign_pending(db, actor)      # new default tasks may unlock work that was waiting
    return _prefs_out(db, u)


@router.put("/users/{uid}/availability")
def put_availability(uid: int, body: AvailabilityIn, db: Session = Depends(get_db, scope="function"),
                     actor: User = Depends(current_user)):
    u = _target(db, uid)
    if uid == actor.id:
        if body.availability not in SELF_AVAILABILITY:
            raise HTTPException(403, "On Leave can only be set by an administrator")
    else:
        if not has(actor, "employees.write"):
            raise HTTPException(403, "Missing permission: employees.write")
        _guard_rank(actor, u.role.rank)
    e = u.employee or Employee(user_id=uid)
    u.employee = e
    old, e.availability = e.availability, body.availability
    audit(db, actor, "employee.availability", "user", uid, {"from": old, "to": body.availability})
    emit(db, "employee.availability", {"user_id": uid, "availability": body.availability}, permission="employees.read")
    db.flush()
    if old == "on_leave" and e.availability != "on_leave":   # somebody came back: waiting work can go to them
        from app.services.assignment import maybe_assign_pending
        maybe_assign_pending(db, actor)
    return {"user_id": uid, "availability": e.availability}


@router.get("/audit")
def audit_log(entity: str | None = None, entity_id: str | None = None, action: str | None = None,
              user_id: int | None = None, limit: int = 200, offset: int = 0,
              db: Session = Depends(get_db, scope="function"), _=Depends(require("audit.read"))):
    q = select(AuditLog).order_by(AuditLog.id.desc())
    for col, val in ((AuditLog.entity, entity), (AuditLog.entity_id, entity_id), (AuditLog.action, action), (AuditLog.user_id, user_id)):
        if val not in (None, ""):
            q = q.where(col == val)
    return [{"id": a.id, "user_id": a.user_id, "action": a.action, "entity": a.entity, "entity_id": a.entity_id,
             "detail": a.detail, "at": a.created_at} for a in db.scalars(q.limit(min(limit, 1000)).offset(offset))]


@router.get("/tasks/{tid}/history")
def task_history(tid: int, db: Session = Depends(get_db, scope="function"), _=Depends(require("tasks.assign"))):
    """Every assignment / claim / reassignment / reschedule / cancel recorded for one task."""
    rows = db.scalars(select(AuditLog).where(AuditLog.entity == "component_process", AuditLog.entity_id == str(tid))
                      .order_by(AuditLog.id))
    return [{"id": a.id, "user_id": a.user_id, "action": a.action, "detail": a.detail, "at": a.created_at} for a in rows]
