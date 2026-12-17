"""v4.1 shared department work.

Rules (from the owner's brief):
  * work must never be stuck on one person: any employee who is eligible for the task's process can update and complete it;
  * joining is permanent: there is no leave / remove operation anywhere (not even for admins) - history and XP follow the people who worked;
  * every update is already an append-only ProductionLog row (who / when / how many); participants are who took part.
"""
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import has
from app.models import ComponentProcess, ProductionLog, User
from app.models.production import TaskParticipant
from app.services.audit import audit


def is_participant(db: Session, step_id: int, user_id: int) -> bool:
    return db.scalar(select(TaskParticipant.id).where(TaskParticipant.component_process_id == step_id,
                                                       TaskParticipant.user_id == user_id)) is not None


def is_department_member(db: Session, user: User, step: ComponentProcess) -> bool:
    from app.services.assignment import can_user_work_step
    return has(user, "production.update_own") and can_user_work_step(db, user, step)


def can_contribute(db: Session, user: User, step: ComponentProcess) -> bool:
    return is_participant(db, step.id, user.id) or step.assigned_user_id == user.id or is_department_member(db, user, step)


def ensure_participant(db: Session, step: ComponentProcess, user: User, via: str, shared_by: User | None = None,
                       record_audit: bool = True) -> bool:
    """Idempotent. Returns True when a new participant row was created. The first person to take an unassigned task becomes its
    lead (assigned_user_id) - that is a label for lists, never a lock."""
    if is_participant(db, step.id, user.id):
        return False
    try:
        with db.begin_nested():
            db.add(TaskParticipant(component_process_id=step.id, user_id=user.id, joined_via=via,
                                   shared_by_user_id=shared_by.id if shared_by else None))
            db.flush()
    except IntegrityError:          # two simultaneous joins by the same person
        return False
    if step.assigned_user_id is None:
        from datetime import datetime, timezone
        step.assigned_user_id = user.id
        step.claimed_at = datetime.now(timezone.utc)
        if step.status == "not_started":
            step.status = "assigned"
    if record_audit:
        audit(db, user, "task.join" if not shared_by else "task.share", "component_process", step.id,
              {"via": via, "user_id": user.id, "shared_by": shared_by.id if shared_by else None, "process": step.process.name})
    return True


def participants(db: Session, step: ComponentProcess) -> list[dict]:
    pieces = {r[0]: (int(r[1]), int(r[2]), r[3]) for r in db.execute(
        select(ProductionLog.user_id, func.coalesce(func.sum(ProductionLog.completed_delta), 0),
               func.coalesce(func.sum(ProductionLog.rejected_delta), 0), func.max(ProductionLog.created_at))
        .where(ProductionLog.component_process_id == step.id).group_by(ProductionLog.user_id))}
    out = []
    for tp, u in db.execute(select(TaskParticipant, User).join(User, User.id == TaskParticipant.user_id)
                            .where(TaskParticipant.component_process_id == step.id).order_by(TaskParticipant.id)):
        done, rej, last = pieces.get(u.id, (0, 0, None))
        out.append({"user_id": u.id, "name": u.full_name, "employee_id": u.employee.id if u.employee else None,
                    "joined_via": tp.joined_via, "joined_at": tp.joined_at, "is_lead": step.assigned_user_id == u.id,
                    "completed": done, "rejected": rej, "last_update": last})
    return out


def share(db: Session, step: ComponentProcess, actor: User, target_user_id: int) -> bool:
    from app.services.assignment import can_user_work
    if not (is_participant(db, step.id, actor.id) or has(actor, "tasks.assign")):
        raise HTTPException(403, "Only a participant (or a manager) can share this task")
    target = db.get(User, target_user_id)
    if not target or not target.is_active:
        raise HTTPException(422, "Employee not found or inactive")
    from app.services.assignment import can_user_work_step
    if not can_user_work_step(db, target, step):
        raise HTTPException(422, f"{target.full_name} is not eligible for '{step.process.name}'")
    created = ensure_participant(db, step, target, "shared", shared_by=actor)
    if created:
        from app.services.notify import notify_users
        o = step.component.suborder.order
        notify_users(db, [target.id], "task_shared", f"{actor.full_name} shared a task with you",
                     f"{step.process.name} - {step.component.name} (order {o.order_number})", {"task_id": step.id, "order_id": o.id})
    return created


def colleagues(db: Session, step: ComponentProcess, actor: User) -> list[dict]:
    """Active employees who could be brought onto this task (eligible for its process, not already participants, not the actor)."""
    from app.services.assignment import can_user_work_step
    taking = {r for r in db.scalars(select(TaskParticipant.user_id).where(TaskParticipant.component_process_id == step.id))}
    out = []
    for u in db.scalars(select(User).where(User.is_active.is_(True)).order_by(User.full_name)):
        if u.id == actor.id or u.id in taking or not has(u, "production.update_own"):
            continue
        if can_user_work_step(db, u, step):
            out.append({"user_id": u.id, "name": u.full_name})
    return out
