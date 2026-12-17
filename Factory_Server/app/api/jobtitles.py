"""Job titles (designations) and which manufacturing stages each title can perform."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.api.deps import current_user, require
from app.core.db import get_db
from app.models import Employee, EmployeeJobTitle, JobTitle, JobTitleProcess, Process, User
from app.schemas.auth import JobTitleIn, JobTitlePatch
from app.services.audit import audit

router = APIRouter(tags=["job titles"])


def _out(db: Session, t: JobTitle) -> dict:
    pids = list(db.scalars(select(JobTitleProcess.process_id).where(JobTitleProcess.job_title_id == t.id)))
    names = [p.name for p in db.scalars(select(Process).where(Process.id.in_(pids)))] if pids else []
    n = db.scalar(select(func.count()).select_from(Employee).where(Employee.job_title_id == t.id))
    return {"id": t.id, "name": t.name, "is_active": t.is_active, "process_ids": sorted(pids),
            "processes": sorted(names), "employees": n}


def _set_processes(db: Session, t: JobTitle, ids: list[int]):
    if ids and len(db.scalars(select(Process.id).where(Process.id.in_(ids))).all()) != len(set(ids)):
        raise HTTPException(422, "Unknown process id")
    for row in db.scalars(select(JobTitleProcess).where(JobTitleProcess.job_title_id == t.id)):
        db.delete(row)
    db.flush()
    for pid in set(ids):
        db.add(JobTitleProcess(job_title_id=t.id, process_id=pid))
    db.flush()


@router.get("/job-titles")
def list_job_titles(db: Session = Depends(get_db, scope="function"), _=Depends(current_user)):
    return [_out(db, t) for t in db.scalars(select(JobTitle).order_by(JobTitle.name))]


@router.post("/job-titles", status_code=201)
def create_job_title(body: JobTitleIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("jobtitles.write"))):
    if db.scalar(select(JobTitle).where(func.lower(JobTitle.name) == body.name.strip().lower())):
        raise HTTPException(409, "Job title already exists")
    t = JobTitle(name=body.name.strip())
    db.add(t)
    db.flush()
    _set_processes(db, t, body.process_ids)
    audit(db, u, "jobtitle.create", "job_title", t.id, {"name": t.name})
    return _out(db, t)


@router.patch("/job-titles/{tid}")
def patch_job_title(tid: int, body: JobTitlePatch, db: Session = Depends(get_db, scope="function"),
                    u: User = Depends(require("jobtitles.write"))):
    t = db.get(JobTitle, tid)
    if not t:
        raise HTTPException(404, "Job title not found")
    d = body.model_dump(exclude_unset=True)
    if d.get("name") and db.scalar(select(JobTitle).where(func.lower(JobTitle.name) == d["name"].strip().lower(), JobTitle.id != tid)):
        raise HTTPException(409, "Another job title already has that name")
    if "process_ids" in d:
        _set_processes(db, t, d.pop("process_ids") or [])
    for k, v in d.items():
        setattr(t, k, v.strip() if k == "name" else v)
    audit(db, u, "jobtitle.update", "job_title", t.id, body.model_dump(exclude_unset=True))
    from app.services.assignment import maybe_assign_pending
    maybe_assign_pending(db, u)
    return _out(db, t)


def _blockers(db: Session, tid: int) -> dict:
    primary = db.scalar(select(func.count()).select_from(Employee).where(Employee.job_title_id == tid)) or 0
    secondary = db.scalar(select(func.count()).select_from(EmployeeJobTitle).where(EmployeeJobTitle.job_title_id == tid)) or 0
    return {"employees": int(primary), "additional_titles": int(secondary)}


@router.get("/job-titles/{tid}/deletion-check")
def job_title_deletion_check(tid: int, db: Session = Depends(get_db, scope="function"), _=Depends(require("jobtitles.write"))):
    """v4.3: say BEFORE deleting whether anybody still depends on a job title (history is never destroyed - deactivate instead)."""
    t = db.get(JobTitle, tid)
    if not t:
        raise HTTPException(404, "Job title not found")
    b = _blockers(db, tid)
    can = not (b["employees"] or b["additional_titles"])
    return {"can_delete": can, **b, "reason": "Nobody holds this title." if can else
            f"{b['employees']} employee(s) hold it as their job title and {b['additional_titles']} as an additional title.",
            "alternative": "" if can else "Deactivate the title instead: it keeps working for people who hold it but cannot be given to anyone new."}


@router.delete("/job-titles/{tid}", status_code=204)
def delete_job_title(tid: int, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("jobtitles.write"))):
    t = db.get(JobTitle, tid)
    if not t:
        raise HTTPException(404, "Job title not found")
    if any(_blockers(db, tid).values()):
        raise HTTPException(409, "Employees still hold this title; move them first, or deactivate the title instead")
    for row in db.scalars(select(JobTitleProcess).where(JobTitleProcess.job_title_id == tid)):
        db.delete(row)
    audit(db, u, "jobtitle.delete", "job_title", tid, {"name": t.name})
    db.delete(t)
