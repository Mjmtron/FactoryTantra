"""Production corrections: the original log is never edited. Approval appends a NEW production log (the
difference) and an XP reversal row, so history stays complete and auditable."""
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import has
from app.models import ProductionCorrection, ProductionLog, User, XpTransaction
from app.services import anomaly, xp_ledger
from app.services.audit import audit
from app.services.events import emit
from app.services.notify import notify_users
from app.services.workflow import dependency_state
from app.core.permissions import NON_FLOOR_ROLES

# class -> (description, external). External causes never reduce XP and are not blamed on the employee.
ERROR_CLASSES = {
    "forgotten_update": ("Update entered late / forgotten", False),
    "incorrect_quantity": ("Wrong quantity entered", False),
    "wrong_material": ("Wrong material selected", False),
    "duplicate_entry": ("Duplicate entry", False),
    "incorrect_rejection": ("Wrong rejection quantity", False),
    "machine_failure": ("Machine failure (external)", True),
    "material_defect": ("Defective material (external)", True),
    "drawing_error": ("Drawing / engineering error (external)", True),
    "other": ("Other", False),
    "undo": ("Undone by the employee within 60 seconds", False),   # v4.3 self-service undo (services/undo.py)
}


def _now():
    return datetime.now(timezone.utc)


def request_correction(db: Session, user: User, log_id: int, corrected_completed: int, corrected_rejected: int,
                       reason: str, error_class: str) -> ProductionCorrection:
    from app.services import production as prod
    log = db.get(ProductionLog, log_id)
    if log is None:
        raise HTTPException(404, "Production entry not found")
    if log.id in set(db.scalars(select(ProductionCorrection.reversal_log_id)
                                .where(ProductionCorrection.reversal_log_id.is_not(None)))):
        raise HTTPException(409, "This entry is itself a correction record and cannot be corrected again; "
                                 "request a correction of the original entry")
    if log.user_id != user.id and not has(user, "production.correct"):
        raise HTTPException(403, "You can only request corrections of your own entries")
    if error_class not in ERROR_CLASSES:
        raise HTTPException(422, f"error_class must be one of {sorted(ERROR_CLASSES)}")
    if len((reason or "").strip()) < 5:
        raise HTTPException(422, "A reason of at least 5 characters is required")
    if corrected_completed < 0 or corrected_rejected < 0:
        raise HTTPException(422, "Corrected quantities cannot be negative")
    if log.completed_delta == corrected_completed and log.rejected_delta == corrected_rejected:
        raise HTTPException(422, "The corrected values are the same as the original entry")
    if db.scalar(select(ProductionCorrection).where(ProductionCorrection.production_log_id == log_id,
                                                    ProductionCorrection.status == "pending")):
        raise HTTPException(409, "A correction for this entry is already waiting for a decision")
    corr = ProductionCorrection(production_log_id=log.id, component_process_id=log.component_process_id,
                                requested_by=user.id, original_user_id=log.user_id,
                                original_completed=log.completed_delta, original_rejected=log.rejected_delta,
                                corrected_completed=corrected_completed, corrected_rejected=corrected_rejected,
                                reason=reason.strip(), error_class=error_class)
    db.add(corr)
    db.flush()
    audit(db, user, "correction.request", "production_logs", log.id, {"correction_id": corr.id, "reason": corr.reason})
    anomaly.check_corrections(db, log.user_id, log)
    # People with the permission correct without a second approver (still fully recorded); employees need approval.
    if has(user, "production.correct"):
        decide(db, user, corr.id, approve=True, note="Applied by a user with correction permission")
    else:
        from app.services.notify import notify_permission
        notify_permission(db, "production.correct", "correction_requested", "Correction requested",
                          f"{user.full_name}: {corr.reason}", {"correction_id": corr.id})
    return corr


def decide(db: Session, actor: User, correction_id: int, approve: bool, note: str = "") -> ProductionCorrection:
    from app.services import production as prod
    corr = db.scalar(select(ProductionCorrection).where(ProductionCorrection.id == correction_id).with_for_update())
    if corr is None:
        raise HTTPException(404, "Correction not found")
    if corr.status != "pending":
        raise HTTPException(409, f"Correction already {corr.status}")
    if not has(actor, "production.correct"):
        raise HTTPException(403, "Missing permission: production.correct")
    if not approve:
        if not note.strip():
            raise HTTPException(422, "Give a reason when rejecting a correction")
        corr.status, corr.decided_by, corr.decided_at, corr.decision_note = "rejected", actor.id, _now(), note.strip()
        audit(db, actor, "correction.reject", "production_corrections", corr.id, {"note": note})
        notify_users(db, [corr.requested_by], "correction_decided", "Correction not applied", note.strip(),
                     {"correction_id": corr.id})
        return corr
    return apply_correction(db, actor, corr, note)


def apply_correction(db: Session, actor: User, corr: ProductionCorrection, note: str = "", undo: bool = False,
                     notify: bool = True) -> ProductionCorrection:
    """Writes the reversal log, XP difference and status recompute for ONE pending correction row. Permission checks are the
    caller's job (decide() needs production.correct; services/undo.py has its own strict 60-second / own-entry / latest-entry gates)."""
    from app.services import production as prod
    log = db.get(ProductionLog, corr.production_log_id)
    step = prod.get_step_locked(db, corr.component_process_id)
    d_c = corr.corrected_completed - corr.original_completed
    d_r = corr.corrected_rejected - corr.original_rejected
    new_completed, new_rejected = step.completed_qty + d_c, step.rejected_qty + d_r
    if new_completed < 0 or new_rejected < 0:
        raise HTTPException(409, "Later production already depends on these pieces; the correction would take the "
                                 "task below zero")
    if new_completed > step.effective_required:
        raise HTTPException(409, f"Corrected total {new_completed} would exceed the target {step.effective_required}")
    dep = dependency_state(step)
    if dep["limit"] is not None and d_c > 0 and new_completed > dep["limit"] and not step.dependency_override_by:
        raise HTTPException(409, f"Only {dep['limit']} piece(s) have arrived from the previous step")

    d_w = -log.rework_delta if undo else 0
    if undo and step.rework_qty + d_w < 0:
        raise HTTPException(409, "Rework count changed since this entry; ask an admin to correct it")
    step.completed_qty, step.rejected_qty = new_completed, new_rejected
    step.rework_qty += d_w
    if log.rejection_mode == "subtract":
        step.written_off_qty = max(step.written_off_qty + d_r, 0)
    old_status = step.status
    step.status = "in_progress"
    step.status = prod.compute_status(step)
    if step.status == "completed":
        step.completed_at = step.completed_at or prod._now()
    elif old_status == "completed":
        step.completed_at = None
    rev = ProductionLog(component_process_id=step.id, user_id=actor.id, machine_id=log.machine_id,
                        completed_delta=d_c, rejected_delta=d_r, rework_delta=d_w, rejection_mode="",
                        status_after=step.status, xp_awarded=0,
                        note=f"CORRECTION #{corr.id} of entry #{log.id}: {corr.reason}")
    db.add(rev)
    db.flush()

    # XP: recompute what the original entry should have earned and book only the difference.
    external = ERROR_CLASSES[corr.error_class][1]
    old_xp = xp_ledger.award_for_log(db, log.id)
    new_xp = old_xp
    if old_xp or log.xp_awarded:
        from app.services.xp import xp_for_update
        from app.services.xp_engine import compute_xp
        original = db.scalar(select(XpTransaction).where(
            XpTransaction.production_log_id == log.id, XpTransaction.kind == "award"))
        det = original.details if original else {}
        cx = step.process.complexity
        if det.get("mode") == "adaptive":
            f = det.get("factors", {})
            new_xp = compute_xp(corr.corrected_completed, corr.corrected_rejected, det["inputs"]["rework"], cx,
                                xp_ledger.get_config(db), f.get("productivity"), f.get("consistency"),
                                f.get("team"))["xp"]
        else:
            new_xp = xp_for_update(corr.corrected_completed, corr.corrected_rejected, cx, det.get("on_time", True))
        if original is None:
            old_xp = log.xp_awarded     # entry from before the ledger existed
    shared = bool(db.scalar(select(XpTransaction.id).where(
        XpTransaction.production_log_id == log.id, XpTransaction.kind == "award",
        XpTransaction.details["split_share"].astext.is_not(None)).limit(1)))
    if shared:
        new_xp = old_xp      # XP of a shared-task entry is split between people: a manager adjusts it via /xp/adjust
        note = (note.strip() + " [Shared-task entry: XP not changed automatically - adjust with /xp/adjust]").strip()
    delta = new_xp - old_xp
    if external and delta < 0:
        delta = 0                        # machine / material / drawing problems never cost the employee XP
    if delta and log.user_id and not db.get(User, log.user_id).is_non_floor:
        bucket = "earned"
        cur = xp_ledger.balances(db, log.user_id)["earned"]
        delta = max(delta, -cur)         # never below zero
        if delta:
            xp_ledger._add(db, log.user_id, bucket, "reversal", delta, log_id=log.id,
                           reason=f"Correction #{corr.id}: {corr.reason}",
                           details={"correction_id": corr.id, "old_xp": old_xp, "new_xp": new_xp,
                                    "external_cause": external}, actor=actor, key=f"corr:{corr.id}:xp")
    corr.xp_delta = delta
    corr.status, corr.decided_by, corr.decided_at, corr.decision_note = "approved", actor.id, _now(), note.strip()
    corr.reversal_log_id = rev.id
    corr.material_adjustment_needed = bool(step.process.consumes_material)   # stock ledger is NOT auto-reversed
    prod.recompute_component(db, step.component)
    prod.recompute_order_status(db, step.component.suborder.order)
    if step.status != old_status:
        prod._after_status_change(db, step, actor)
    audit(db, actor, "correction.approve", "production_corrections", corr.id,
          {"log_id": log.id, "d_completed": d_c, "d_rejected": d_r, "xp_delta": delta, "external": external})
    emit(db, "production.updated", {"step_id": step.id, "component_id": step.component_id,
                                    "completed": step.completed_qty, "pending": step.pending_qty,
                                    "status": step.status}, permission="orders.read")
    if notify:
        notify_users(db, [corr.original_user_id], "correction_decided", "Production entry corrected",
                     f"{corr.reason}" + (f" (XP {delta:+d})" if delta else ""), {"correction_id": corr.id})
    return corr


def undone_log_ids():
    """Sub-select of production-log ids that were reversed by an approved UNDO: analytics that count raw positive entries
    exclude them (the reversal log carries a 'CORRECTION #' note, which those queries already ignore)."""
    return select(ProductionCorrection.production_log_id).where(ProductionCorrection.error_class == "undo",
                                                                ProductionCorrection.status == "approved")
