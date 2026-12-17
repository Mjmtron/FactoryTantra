"""Storage Guardian API (owner + admin). Nothing here can delete protected data; clean-up runs are dry-run by default."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import require
from app.core.db import get_db
from app.models import CleanupRun, Order, User
from app.services import storage_guardian as sg

router = APIRouter(prefix="/storage", tags=["storage"])
P = "storage.manage"


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db, scope="function"), _=Depends(require(P))):
    return sg.dashboard(db)


@router.get("/config")
def get_config(db: Session = Depends(get_db, scope="function"), _=Depends(require(P))):
    return sg.get_cfg(db)


@router.put("/config")
def put_config(body: dict, db: Session = Depends(get_db, scope="function"), u: User = Depends(require(P))):
    try:
        return sg.set_cfg(db, u, body)
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.post("/cleanup")
def cleanup(dry_run: bool = True, db: Session = Depends(get_db, scope="function"), u: User = Depends(require(P))):
    return sg.run_cleanup(db, u, dry_run)


@router.get("/runs")
def runs(limit: int = 20, db: Session = Depends(get_db, scope="function"), _=Depends(require(P))):
    return [{"id": r.id, "started_at": r.started_at, "dry_run": r.dry_run, "bytes_freed": r.bytes_freed,
             "warnings": r.warnings, "report": r.report}
            for r in db.scalars(select(CleanupRun).order_by(CleanupRun.id.desc()).limit(min(limit, 100)))]


@router.get("/duplicates")
def duplicates(db: Session = Depends(get_db, scope="function"), _=Depends(require(P))):
    return sg.duplicates(db)


@router.get("/db-health")
def db_health(db: Session = Depends(get_db, scope="function"), _=Depends(require(P))):
    return sg.db_health(db)


@router.post("/db-maintain")
def db_maintain(db: Session = Depends(get_db, scope="function"), u: User = Depends(require("system.configure"))):
    return sg.db_maintain(db, u)


class BackupIn(BaseModel):
    name: str
    location: str = "primary"


@router.get("/backups")
def backups(db: Session = Depends(get_db, scope="function"), _=Depends(require(P))):
    return sg.backup_overview(db)


@router.post("/backups/verify")
def verify(body: BackupIn, db: Session = Depends(get_db, scope="function"), _=Depends(require(P))):
    try:
        return sg.verify_backup(sg._backup_path(db, body.name, body.location))
    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(404 if isinstance(e, FileNotFoundError) else 422, str(e))


@router.post("/backups/mirror")
def mirror(body: BackupIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require(P))):
    try:
        return sg.mirror_backup(db, u, body.name)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.post("/backups/restore-test")
def restore_test(body: BackupIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("system.configure"))):
    try:
        return sg.restore_test(db, u, body.name, body.location)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except (ValueError, RuntimeError) as e:
        raise HTTPException(422, str(e))


@router.get("/archive-candidates")
def archive_candidates(days: int = 180, db: Session = Depends(get_db, scope="function"), _=Depends(require(P))):
    return sg.archive_candidates(db, max(days, 1))


@router.post("/orders/{oid}/archive")
def archive(oid: int, db: Session = Depends(get_db, scope="function"), u: User = Depends(require(P))):
    o = db.get(Order, oid)
    if not o:
        raise HTTPException(404, "Order not found")
    try:
        sg.archive_order(db, u, o)
    except ValueError as e:
        raise HTTPException(409, str(e))
    return {"id": o.id, "archived_at": o.archived_at}


@router.post("/orders/{oid}/unarchive")
def unarchive(oid: int, db: Session = Depends(get_db, scope="function"), u: User = Depends(require(P))):
    o = db.get(Order, oid)
    if not o:
        raise HTTPException(404, "Order not found")
    sg.unarchive_order(db, u, o)
    return {"id": o.id, "archived_at": None}
