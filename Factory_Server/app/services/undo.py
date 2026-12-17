"""v4.3 one-minute UNDO of a task update.

The ledger is append-only, so an undo never edits or deletes the original entry. It is an automatically approved
correction (error_class 'undo') that appends an exact reversal log, books the XP difference and recomputes the task - the
same audited mechanism admins use, with these extra safety gates (all checked on the SERVER, never trusted from the app):
  1. only the person who made the entry can undo it (an admin uses the normal correction flow);
  2. within UNDO_WINDOW_SECONDS of the entry, measured with the database clock;
  3. the entry is still the LATEST production entry of the task (anyone else updated since -> 409, nothing changes);
  4. it was not already undone/corrected, and is not itself a correction record;
  5. no downstream stage has recorded production on top of it, and no stage-level XP has been paid for it;
  6. it did not consume stock (the stock ledger is immutable) -> an admin corrects those through Corrections.
Both the original entry and the reversal stay in production_logs; the audit log records who undid what and when."""
from datetime import timedelta
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models import ComponentProcess, ProductionCorrection, ProductionLog, User, XpTransaction
from app.services import corrections
from app.services.audit import audit
from app.services.workflow import enabled_steps

UNDO_WINDOW_SECONDS = 60


def window_info(db: Session, log: ProductionLog) -> dict:
    now = db.scalar(select(func.now()))
    left = UNDO_WINDOW_SECONDS - (now - log.created_at).total_seconds()
    return {"log_id": log.id, "window_seconds": UNDO_WINDOW_SECONDS, "seconds_left": max(int(left), 0),
            "undo_until": (log.created_at + timedelta(seconds=UNDO_WINDOW_SECONDS)).isoformat()}


def undo_log(db: Session, user: User, log_id: int) -> dict:
    from app.services import production as prod
    log = db.get(ProductionLog, log_id)
    if log is None:
        raise HTTPException(404, "Update not found")
    if log.user_id != user.id:
        raise HTTPException(403, "You can only undo your own updates")
    if (log.note or "").startswith("CORRECTION #"):
        raise HTTPException(409, "A correction record cannot be undone")
    step = prod.get_step_locked(db, log.component_process_id)          # row lock: serialises with concurrent updates
    now = db.scalar(select(func.now()))
    if (now - log.created_at).total_seconds() > UNDO_WINDOW_SECONDS:
        raise HTTPException(409, f"The {UNDO_WINDOW_SECONDS}-second undo time has passed. Ask an admin to correct the entry")
    if db.scalar(select(ProductionCorrection.id).where(ProductionCorrection.production_log_id == log.id,
                                                       ProductionCorrection.status.in_(("approved", "pending")))):
        raise HTTPException(409, "This update was already undone or corrected")
    latest = db.scalar(select(func.max(ProductionLog.id)).where(ProductionLog.component_process_id == step.id))
    if latest != log.id:
        raise HTTPException(409, "Someone updated this task after you, so this update can no longer be undone safely")
    if step.process.consumes_material and (log.completed_delta + log.rejected_delta) > 0:
        raise HTTPException(409, f"{step.process.name} used stock for this update. Ask an admin to correct it so the stock stays right")
    for s in enabled_steps(step.component):
        if s.sequence > step.sequence and (s.completed_qty > 0 or s.rejected_qty > 0):
            raise HTTPException(409, f"'{s.process.name}' has already started on these pieces, so this cannot be undone")
    order_id = step.component.suborder.order_id
    if db.scalar(select(XpTransaction.id).where(XpTransaction.idempotency_key.like(f"ordxp:{order_id}:{step.process_id}:%")).limit(1)):
        raise HTTPException(409, "The XP for this stage was already paid, so this cannot be undone. Ask an admin to correct it")
    corr = ProductionCorrection(production_log_id=log.id, component_process_id=step.id, requested_by=user.id,
                                original_user_id=log.user_id, original_completed=log.completed_delta,
                                original_rejected=log.rejected_delta, corrected_completed=0, corrected_rejected=0,
                                reason="Undone by the employee within 60 seconds", error_class="undo")
    db.add(corr)
    db.flush()
    corrections.apply_correction(db, user, corr, "Self-service undo", undo=True, notify=False)
    audit(db, user, "task.undo", "component_process", step.id,
          {"original_log_id": log.id, "reversal_log_id": corr.reversal_log_id, "correction_id": corr.id,
           "undone": {"completed": log.completed_delta, "rejected": log.rejected_delta, "rework": log.rework_delta},
           "xp_delta": corr.xp_delta, "original_at": log.created_at.isoformat()})
    return {"undone": True, "original_log_id": log.id, "reversal_log_id": corr.reversal_log_id, "xp_delta": corr.xp_delta,
            "task_id": step.id}
