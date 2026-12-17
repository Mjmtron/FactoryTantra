"""Owner-only view of the weekly clean-up and a button to run it now."""
import asyncio
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.api.deps import require
from app.core.db import get_db
from app.models import User
from app.services import retention
from app.services.audit import audit

router = APIRouter(tags=["maintenance"])


@router.get("/system/retention")
def retention_status(db: Session = Depends(get_db, scope="function"), _=Depends(require("system.configure"))):
    """Clean-up policy, when it last ran, database / storage size and the biggest tables."""
    return retention.status(db)


@router.post("/system/retention/run")
async def retention_run(dry_run: bool = False, db: Session = Depends(get_db, scope="function"),
                        u: User = Depends(require("system.configure"))):
    """Run the clean-up now (dry_run=true only reports what it would remove)."""
    audit(db, u, "system.retention_run", "system", "", {"dry_run": dry_run})
    db.commit()
    return await asyncio.to_thread(retention.run_and_commit, dry_run)
