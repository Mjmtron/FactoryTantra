"""v2.3 Adaptive Workforce Intelligence API: XP ledger, XP configuration, corrections, anomaly flags."""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import current_user, has, require
from app.core.db import get_db
from app.models import (AnomalyRecord, Component, ComponentProcess, Process, ProductionCorrection, ProductionLog,
                        User)
from app.services import corrections as corr_svc
from app.services import xp_ledger
from app.services.audit import audit
from app.services.xp_engine import DEFAULT_CONFIG
from app.core.permissions import NON_FLOOR_ROLES

router = APIRouter(tags=["awi"])


# ------------------------------------------------------------------ XP
class XpAdjustIn(BaseModel):
    user_id: int
    bucket: str = "bonus"
    amount: int
    reason: str = Field(min_length=5, max_length=300)


class XpConfigIn(BaseModel):
    weights: dict | None = None
    multiplier_min: float | None = None
    multiplier_max: float | None = None
    neutral_factor: float | None = None
    rework_factor: float | None = None
    require_verification: bool | None = None
    max_complexity: int | None = None
    mode: str | None = None        # legacy | adaptive


def _can_see(user: User, target_id: int) -> bool:
    return user.id == target_id or has(user, "xp.adjust") or has(user, "employees.read")


@router.get("/xp/me")
def my_xp(limit: int = 50, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    if user.is_non_floor:
        return {"enabled": False}
    from app.services import order_xp
    order_xp.release_deferred(db, user.id)          # v4.1: carried-over (over-cap) XP is released as soon as the cap allows
    db.commit()
    return {"enabled": True, "balances": xp_ledger.balances(db, user.id),
            "history": xp_ledger.history(db, user.id, min(limit, 200))}


@router.get("/xp/users/{user_id}")
def user_xp(user_id: int, limit: int = 100, offset: int = 0, db: Session = Depends(get_db, scope="function"),
            user: User = Depends(current_user)):
    if not _can_see(user, user_id):
        raise HTTPException(403, "You can only see your own XP history")
    return {"balances": xp_ledger.balances(db, user_id), "history": xp_ledger.history(db, user_id, min(limit, 500), offset)}


@router.post("/xp/adjust")
def adjust_xp(body: XpAdjustIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(require("xp.adjust"))):
    row = xp_ledger.adjust(db, user, body.user_id, body.bucket, body.amount, body.reason)
    return {"id": row.id, "balances": xp_ledger.balances(db, body.user_id)}


@router.post("/xp/verify/{log_id}")
def verify_xp(log_id: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(require("production.verify"))):
    released = xp_ledger.release_pending(db, log_id, user)
    return {"released": released}


@router.get("/xp/config")
def get_xp_config(db: Session = Depends(get_db, scope="function"), user: User = Depends(require("xp.configure"))):
    return {"config": xp_ledger.get_config(db), "mode": xp_ledger.get_mode(db), "defaults": DEFAULT_CONFIG}


@router.put("/xp/config")
def put_xp_config(body: XpConfigIn, db: Session = Depends(get_db, scope="function"),
                  user: User = Depends(require("xp.configure"))):
    data = body.model_dump(exclude_none=True)
    mode = data.pop("mode", None)
    if mode:
        xp_ledger.set_mode(db, user, mode)
    if data:
        merged = {**xp_ledger.get_config(db), **data}
        if "weights" in data:
            merged["weights"] = {**xp_ledger.get_config(db)["weights"], **data["weights"]}
        xp_ledger.set_config(db, user, merged)
    return {"config": xp_ledger.get_config(db), "mode": xp_ledger.get_mode(db)}


# ------------------------------------------------------------------ corrections
class CorrectionIn(BaseModel):
    production_log_id: int
    corrected_completed: int = Field(ge=0)
    corrected_rejected: int = Field(ge=0)
    reason: str = Field(min_length=5, max_length=500)
    error_class: str


class DecisionIn(BaseModel):
    approve: bool
    note: str = ""


def corr_out(c: ProductionCorrection) -> dict:
    return {k: getattr(c, k) for k in ("id", "production_log_id", "component_process_id", "requested_by",
            "original_user_id", "original_completed", "original_rejected", "corrected_completed",
            "corrected_rejected", "reason", "error_class", "status", "decided_by", "decided_at", "decision_note",
            "reversal_log_id", "xp_delta", "material_adjustment_needed", "created_at")}


@router.get("/corrections/error-classes")
def error_classes(user: User = Depends(current_user)):
    return [{"code": k, "label": v[0], "external": v[1]} for k, v in corr_svc.ERROR_CLASSES.items()]


@router.post("/corrections", status_code=201)
def request_correction(body: CorrectionIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    return corr_out(corr_svc.request_correction(db, user, body.production_log_id, body.corrected_completed,
                                                body.corrected_rejected, body.reason, body.error_class))


@router.get("/corrections")
def list_corrections(status: str | None = None, limit: int = 100, db: Session = Depends(get_db, scope="function"),
                     user: User = Depends(current_user)):
    q = select(ProductionCorrection).order_by(ProductionCorrection.id.desc()).limit(min(limit, 500))
    if status:
        q = q.where(ProductionCorrection.status == status)
    if not has(user, "production.correct"):
        q = q.where((ProductionCorrection.requested_by == user.id) | (ProductionCorrection.original_user_id == user.id))
    return [corr_out(c) for c in db.scalars(q)]


@router.post("/corrections/{cid}/decision")
def decide_correction(cid: int, body: DecisionIn, db: Session = Depends(get_db, scope="function"),
                      user: User = Depends(require("production.correct"))):
    return corr_out(corr_svc.decide(db, user, cid, body.approve, body.note))


# ------------------------------------------------------------------ anomalies
class ReviewIn(BaseModel):
    status: str
    note: str = ""


@router.get("/anomalies")
def list_anomalies(status: str = "open", limit: int = 100, db: Session = Depends(get_db, scope="function"),
                   user: User = Depends(require("production.correct"))):
    rows = db.scalars(select(AnomalyRecord).where(AnomalyRecord.status == status)
                      .order_by(AnomalyRecord.id.desc()).limit(min(limit, 500))).all()
    return [{k: getattr(a, k) for k in ("id", "kind", "severity", "user_id", "production_log_id",
             "component_process_id", "message", "details", "status", "review_note", "created_at")} for a in rows]


@router.post("/anomalies/{aid}/review")
def review_anomaly(aid: int, body: ReviewIn, db: Session = Depends(get_db, scope="function"),
                   user: User = Depends(require("production.correct"))):
    if body.status not in ("reviewed", "dismissed"):
        raise HTTPException(422, "status must be reviewed or dismissed")
    a = db.get(AnomalyRecord, aid)
    if a is None:
        raise HTTPException(404, "Flag not found")
    a.status, a.reviewed_by, a.reviewed_at, a.review_note = body.status, user.id, datetime.now(timezone.utc), body.note
    audit(db, user, "anomaly.review", "anomaly_records", aid, {"status": body.status, "note": body.note})
    return {"id": a.id, "status": a.status}


# ------------------------------------------------------------------ own entries (what an employee can ask to correct)
@router.get("/production/my-entries")
def my_entries(limit: int = 30, user_id: int | None = None, db: Session = Depends(get_db, scope="function"),
               user: User = Depends(current_user)):
    uid = user_id or user.id
    if uid != user.id and not has(user, "production.correct"):
        raise HTTPException(403, "You can only list your own entries")
    q = (select(ProductionLog, Component.name, Process.name)
         .join(ComponentProcess, ComponentProcess.id == ProductionLog.component_process_id)
         .join(Component, Component.id == ComponentProcess.component_id)
         .join(Process, Process.id == ComponentProcess.process_id)
         .where(ProductionLog.user_id == uid, ProductionLog.note.not_like("CORRECTION #%"),
                (ProductionLog.completed_delta != 0) | (ProductionLog.rejected_delta != 0))
         .order_by(ProductionLog.id.desc()).limit(max(1, min(limit, 100))))
    out = []
    for log, comp, proc in db.execute(q):
        last = db.scalar(select(ProductionCorrection).where(ProductionCorrection.production_log_id == log.id)
                         .order_by(ProductionCorrection.id.desc()).limit(1))
        out.append({"log_id": log.id, "component": comp, "process": proc, "completed": log.completed_delta,
                    "rejected": log.rejected_delta, "xp_awarded": log.xp_awarded, "note": log.note,
                    "created_at": log.created_at, "correction_status": last.status if last else None})
    return out
