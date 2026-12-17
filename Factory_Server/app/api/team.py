"""v4.3 Factory Team directory for the employee app: who works where, who does which operation, who is free to help.
Only non-confidential fields are returned (no phone, username, XP, pay, permissions); available to every signed-in person."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import current_user
from app.core.db import get_db
from app.models import (Department, Employee, EmployeeJobTitle, JobTitle, JobTitleProcess, Process, User)
from app.services import assignment as asg

router = APIRouter(tags=["team"])

ROLE_LABEL = {"owner": "Owner", "admin": "Admin", "employee": "Employee", "developer": "Developer"}
STATUS_LABEL = {"available": "Available", "busy": "Busy", "on_leave": "On leave", "unavailable": "Unavailable"}


def _operations(db: Session) -> dict[int, list[str]]:
    """user id -> operations (processes) their job title(s) authorise."""
    by_title: dict[int, set[str]] = {}
    for tid, pname in db.execute(select(JobTitleProcess.job_title_id, Process.name).join(Process, Process.id == JobTitleProcess.process_id)
                                 .where(Process.is_enabled.is_(True))):
        by_title.setdefault(tid, set()).add(pname)
    extra: dict[int, set[int]] = {}
    for uid, tid in db.execute(select(EmployeeJobTitle.user_id, EmployeeJobTitle.job_title_id)):
        extra.setdefault(uid, set()).add(tid)
    return {"by_title": by_title, "extra": extra}


@router.get("/team/directory")
def team_directory(department_id: int | None = None, process_id: int | None = Query(None, description="only people who can do this operation"),
                   q: str = Query("", max_length=60), db: Session = Depends(get_db, scope="function"), me: User = Depends(current_user)):
    ops = _operations(db)
    open_counts = asg.open_task_counts(db)
    eligible_ids = {u.id for u in asg.eligible_users(db, process_id)} if process_id else None
    users = db.scalars(select(User).where(User.is_active.is_(True), User.archived_at.is_(None))).unique().all()
    members, my_dept = {}, (me.employee.department_id if me.employee else None)
    ql = q.strip().lower()
    for u in users:
        e: Employee | None = u.employee
        has_place = bool(e and (e.department_id or e.job_title_id))
        if u.role.name == "developer" and u.is_non_floor:
            continue                                     # technical accounts are not part of the shop-floor team
        if u.is_non_floor and not has_place:
            continue                                     # an owner appears only when he has a department / job title
        if department_id is not None and (e is None or e.department_id != department_id):
            continue
        if eligible_ids is not None and u.id not in eligible_ids:
            continue
        titles = ({e.job_title_id} if e and e.job_title_id else set()) | ops["extra"].get(u.id, set())
        operations = sorted({o for t in titles for o in ops["by_title"].get(t, set())})
        if ql and ql not in " ".join([u.full_name, e.department.name if e and e.department else "",
                                      e.job_title.name if e and e.job_title else "", *operations]).lower():
            continue
        avail = e.availability if e else "available"
        tasks = open_counts.get(u.id, 0)
        status = avail if avail != "available" else ("busy" if e and tasks >= e.max_active_tasks else "available")
        members[u.id] = {"user_id": u.id, "name": u.full_name, "initials": "".join(w[0] for w in u.full_name.split()[:2]).upper(),
                         "department_id": e.department_id if e else None, "department": e.department.name if e and e.department else None,
                         "job_title": e.job_title.name if e and e.job_title else None, "role": ROLE_LABEL.get(u.role.name, u.role.name),
                         "status": status, "status_label": STATUS_LABEL.get(status, status), "active_tasks": tasks,
                         "operations": operations, "is_me": u.id == me.id}
    groups: dict[int | None, dict] = {}
    for m in members.values():
        g = groups.setdefault(m["department_id"], {"department_id": m["department_id"], "department": m["department"] or "No department", "members": []})
        g["members"].append(m)
    out = sorted(groups.values(), key=lambda g: (g["department_id"] != my_dept, g["department_id"] is None, g["department"].lower()))
    for g in out:
        g["members"].sort(key=lambda m: (not m["is_me"], m["name"].lower()))
        g["available"] = sum(1 for m in g["members"] if m["status"] == "available")
    return {"my_department_id": my_dept, "total": len(members), "departments": out}
