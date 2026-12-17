"""V4.2 per-task department access.

An administrator can open ONE task (a step of one part) to one more department, e.g. Bending is overloaded so this laser job may
also be taken by the Fabrication team.

Recommended defaults (recorded in the V4.2 notes - change here if the owner decides otherwise):
  * it ADDS access; the process's normal eligibility stays, so work can never be stranded;
  * members of the added department who may do floor work (production.update_own, not an office role) can see, claim, join and update that
    task - exactly like the process's own department; supervisors of that department can manage it;
  * automatic assignment is NOT changed (it still picks from the process's own people); the added department takes the task by claiming;
  * a reason is required, both to add and to remove; everything is audited; the people of the department are notified;
  * removing access only removes what was added: anyone who already took part stays a participant, and their logged work and XP are untouched;
  * a finished or cancelled task cannot be opened to another department.
"""
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import ComponentProcess, Department, Employee, User
from app.models.production import TaskDepartmentAccess
from app.services.audit import audit

CLOSED = ("completed", "cancelled")


def active_rows(db: Session, step_id: int) -> list[TaskDepartmentAccess]:
    return list(db.scalars(select(TaskDepartmentAccess).where(TaskDepartmentAccess.component_process_id == step_id,
                                                              TaskDepartmentAccess.removed_at.is_(None)).order_by(TaskDepartmentAccess.id)))


def extra_department_ids(db: Session, step_id: int) -> set[int]:
    return {r.department_id for r in active_rows(db, step_id)}


def user_has_access(db: Session, user: User, step: ComponentProcess) -> bool:
    """Is this employee in a department that was added to the task (and allowed to do floor work)?"""
    from app.services.assignment import _perm_ok
    e = user.employee
    if e is None or e.department_id is None or not _perm_ok(user):
        return False
    return e.department_id in extra_department_ids(db, step.id)


def listing(db: Session, step: ComponentProcess) -> list[dict]:
    rows = active_rows(db, step.id)
    names = {d.id: d.name for d in db.scalars(select(Department).where(Department.id.in_([r.department_id for r in rows] or [0])))}
    who = {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_([r.added_by for r in rows if r.added_by] or [0])))}
    return [{"department_id": r.department_id, "department": names.get(r.department_id, ""), "reason": r.reason,
             "added_by": who.get(r.added_by, ""), "added_at": r.added_at} for r in rows]


def names_for(db: Session, step_id: int) -> list[str]:
    rows = active_rows(db, step_id)
    if not rows:
        return []
    return [d.name for d in db.scalars(select(Department).where(Department.id.in_([r.department_id for r in rows])).order_by(Department.name))]


def add(db: Session, actor: User, step: ComponentProcess, department_id: int, reason: str) -> bool:
    """True when access was added, False when that department already had it (idempotent)."""
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise HTTPException(422, "A reason is required")
    dept = db.get(Department, department_id)
    if not dept or not getattr(dept, "is_active", True):
        raise HTTPException(422, "Department not found or inactive")
    if step.status in CLOSED or not step.is_enabled:
        raise HTTPException(409, "This task is finished or cancelled - it cannot be opened to another department")
    if department_id in extra_department_ids(db, step.id):
        return False
    db.add(TaskDepartmentAccess(component_process_id=step.id, department_id=department_id, reason=reason, added_by=actor.id))
    db.flush()
    o = step.component.suborder.order
    audit(db, actor, "tasks.department_access_add", "component_process", step.id,
          {"department_id": department_id, "department": dept.name, "reason": reason, "order": o.order_number})
    from app.services.assignment import _perm_ok
    from app.services.notify import notify_users
    members = [u.id for u in db.scalars(select(User).join(Employee, Employee.user_id == User.id)
                                        .where(Employee.department_id == department_id, User.is_active.is_(True))) if _perm_ok(u)]
    if members:
        notify_users(db, members, "task_department_access", f"A task was opened to {dept.name}",
                     f"{step.process.name} - {step.component.name} (order {o.order_number}): {reason}",
                     {"task_id": step.id, "order_id": o.id})
    return True


def remove(db: Session, actor: User, step: ComponentProcess, department_id: int, reason: str) -> bool:
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise HTTPException(422, "A reason is required")
    row = next((r for r in active_rows(db, step.id) if r.department_id == department_id), None)
    if row is None:
        return False
    from datetime import datetime, timezone
    row.removed_by, row.removed_at, row.removed_reason = actor.id, datetime.now(timezone.utc), reason
    db.flush()
    audit(db, actor, "tasks.department_access_remove", "component_process", step.id,
          {"department_id": department_id, "reason": reason, "kept": "participants and logged work stay"})
    return True
