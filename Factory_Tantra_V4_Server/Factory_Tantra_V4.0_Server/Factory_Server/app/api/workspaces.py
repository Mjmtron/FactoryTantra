"""v3.0 role workspaces: switcher list, per-workspace job list, handover view, extra job titles per employee."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from app.api.deps import current_user, require
from app.core.db import get_db
from app.models import Component, EmployeeJobTitle, JobTitle, Process, User
from app.services import workspaces as svc
from app.services.audit import audit
from app.services.workflow import enabled_steps

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


@router.get("/mine")
def mine(db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    return svc.user_workspaces(db, user)


@router.get("/handover/{cid}")
def component_handover(cid: int, db: Session = Depends(get_db, scope="function"), _=Depends(require("orders.read"))):
    """Per required step of one component: how many pieces it has received, done, and may still do right now."""
    c = db.get(Component, cid)
    if not c:
        raise HTTPException(404, "Component not found")
    out = []
    for s in enabled_steps(c):
        h = svc.handover(s)
        out.append({"step_id": s.id, "process": s.process.name, "status": s.status, "completed": s.completed_qty,
                    "rejected": s.rejected_qty, **h})
    skipped = [{"step_id": s.id, "process": s.process.name, "requirement": s.requirement, "reason": s.skip_reason}
               for s in sorted(c.steps, key=lambda s: s.sequence) if s.requirement != "required"]
    return {"component_id": cid, "steps": out, "not_worked": skipped}


class TitlesIn(BaseModel):
    job_title_ids: list[int]


@router.put("/users/{uid}/titles")
def set_extra_titles(uid: int, body: TitlesIn, db: Session = Depends(get_db, scope="function"),
                     actor: User = Depends(require("employees.write"))):
    """Extra job titles (roles) for an employee, on top of their primary job title."""
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "Employee not found")
    ids = set(body.job_title_ids)
    valid = set(db.scalars(select(JobTitle.id).where(JobTitle.id.in_(ids), JobTitle.is_active.is_(True)))) if ids else set()
    if ids - valid:
        raise HTTPException(422, "Unknown or inactive job title")
    db.execute(delete(EmployeeJobTitle).where(EmployeeJobTitle.user_id == uid))
    for i in sorted(ids):
        db.add(EmployeeJobTitle(user_id=uid, job_title_id=i))
    audit(db, actor, "workspaces.titles", "user", uid, {"job_title_ids": sorted(ids)})
    return {"user_id": uid, "extra_job_title_ids": sorted(ids)}


class WsIn(BaseModel):
    workspace: str


@router.put("/processes/{pid}")
def set_process_workspace(pid: int, body: WsIn, db: Session = Depends(get_db, scope="function"),
                          actor: User = Depends(require("workflow.configure"))):
    p = db.get(Process, pid)
    if not p:
        raise HTTPException(404, "Process not found")
    p.workspace = body.workspace.strip().lower()[:30]
    audit(db, actor, "workspaces.process", "process", pid, {"workspace": p.workspace})
    return {"process_id": pid, "workspace": p.workspace}


@router.get("/{key}/jobs")
def jobs(key: str, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    allowed = {w["key"] for w in svc.user_workspaces(db, user)}
    if key not in allowed:
        raise HTTPException(403, "You are not authorised for this workspace")
    return svc.workspace_jobs(db, user, key)
