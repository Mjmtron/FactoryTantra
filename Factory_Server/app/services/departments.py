"""v4.1 department management helpers (membership, process mapping, safe removal)."""
from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import (Component, ComponentProcess, Department, DepartmentProcess, Employee, Machine, Order, Process, Suborder, User)
from app.services.assignment import CLOSED_STATUSES


def process_ids(db: Session, did: int) -> list[int]:
    return list(db.scalars(select(DepartmentProcess.process_id).where(DepartmentProcess.department_id == did)))


def active_tasks(db: Session, did: int, only_orphaned: bool = True) -> int:
    """Open task steps (live orders) of the processes this department handles. With only_orphaned, a process that ANOTHER active
    department also handles is not counted: that work stays reachable if this department goes away."""
    pids = process_ids(db, did)
    if only_orphaned and pids:
        others = set(db.scalars(select(DepartmentProcess.process_id).join(Department, Department.id == DepartmentProcess.department_id)
                                .where(DepartmentProcess.department_id != did, Department.is_active.is_(True))))
        pids = [p for p in pids if p not in others]
    if not pids:
        return 0
    return int(db.scalar(select(func.count(ComponentProcess.id)).join(Component, Component.id == ComponentProcess.component_id)
                         .join(Suborder, Suborder.id == Component.suborder_id).join(Order, Order.id == Suborder.order_id)
                         .where(ComponentProcess.process_id.in_(pids), ComponentProcess.is_enabled.is_(True),
                                ComponentProcess.status.notin_(CLOSED_STATUSES), Order.status.in_(["open", "in_progress"]))) or 0)


def members(db: Session, did: int) -> list[dict]:
    from app.models import JobTitle
    out = []
    for e, u in db.execute(select(Employee, User).join(User, User.id == Employee.user_id).where(Employee.department_id == did)
                           .order_by(User.full_name)):
        jt = db.get(JobTitle, e.job_title_id) if e.job_title_id else None
        out.append({"user_id": u.id, "name": u.full_name, "username": u.username, "role": u.role.name, "job_title": jt.name if jt else None,
                    "is_active": u.is_active})
    return out


def summary(db: Session, d: Department) -> dict:
    return {"id": d.id, "name": d.name, "is_active": d.is_active, "description": d.description or "",
            "member_count": int(db.scalar(select(func.count(Employee.id)).where(Employee.department_id == d.id)) or 0),
            "processes": [{"id": p.id, "name": p.name} for p in db.scalars(select(Process).where(Process.id.in_(process_ids(db, d.id))).order_by(Process.name))]
            if process_ids(db, d.id) else [],
            "active_tasks": active_tasks(db, d.id, only_orphaned=False)}


def delete_blockers(db: Session, d: Department) -> dict:
    return {"active_tasks": active_tasks(db, d.id), "employees": int(db.scalar(select(func.count(Employee.id)).where(Employee.department_id == d.id)) or 0),
            "machines": int(db.scalar(select(func.count(Machine.id)).where(Machine.department_id == d.id)) or 0)}


def reassign_everything(db: Session, src: Department, dst: Department) -> dict:
    """Move people, machines and process responsibilities from src to dst (nothing is lost; open tasks stay reachable)."""
    people = db.execute(update(Employee).where(Employee.department_id == src.id).values(department_id=dst.id)).rowcount or 0
    machines = db.execute(update(Machine).where(Machine.department_id == src.id).values(department_id=dst.id)).rowcount or 0
    have = set(process_ids(db, dst.id))
    moved = 0
    for pid in process_ids(db, src.id):
        if pid not in have:
            db.add(DepartmentProcess(department_id=dst.id, process_id=pid))
            moved += 1
    db.flush()
    return {"employees_moved": people, "machines_moved": machines, "processes_moved": moved}
