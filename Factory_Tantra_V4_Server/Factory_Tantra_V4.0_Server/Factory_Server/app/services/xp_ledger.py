"""XP ledger (append-only xp_transactions). Balances are sums; nothing is edited, only added."""
import json
import uuid
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models import Employee, User, XpTransaction
from app.services.audit import audit
from app.services.settings import get_setting, set_setting
from app.services.xp import level_for_xp
from app.services.xp_engine import DEFAULT_CONFIG, validate_config
from app.core.permissions import NON_FLOOR_ROLES

CONFIG_KEY = "xp_config"
MODE_KEY = "xp_mode"          # "order" (v3.1 default: XP per order milestone) | "legacy" (V2.2 per-piece formula) | "adaptive" (weighted per-piece engine)
MODES = ("order", "legacy", "adaptive")


def get_config(db: Session) -> dict:
    raw = get_setting(db, CONFIG_KEY, "")
    try:
        return validate_config(json.loads(raw)) if raw else validate_config({})
    except ValueError:
        return validate_config({})   # a damaged setting must never stop production updates


def set_config(db: Session, actor: User, cfg: dict) -> dict:
    try:
        full = validate_config(cfg)
    except ValueError as e:
        raise HTTPException(422, str(e))
    old = get_config(db)
    set_setting(db, CONFIG_KEY, json.dumps(full))
    audit(db, actor, "xp.config", "app_settings", CONFIG_KEY, {"old": old, "new": full})
    return full


def get_mode(db: Session) -> str:
    m = get_setting(db, MODE_KEY, "order")
    return m if m in MODES else "order"


def set_mode(db: Session, actor: User, mode: str) -> str:
    if mode not in MODES:
        raise HTTPException(422, f"mode must be one of {MODES}")
    old = get_mode(db)
    set_setting(db, MODE_KEY, mode)
    audit(db, actor, "xp.mode", "app_settings", MODE_KEY, {"old": old, "new": mode})
    return mode


def balances(db: Session, user_id: int) -> dict:
    rows = db.execute(select(XpTransaction.bucket, func.coalesce(func.sum(XpTransaction.amount), 0))
                      .where(XpTransaction.user_id == user_id).group_by(XpTransaction.bucket)).all()
    b = {"earned": 0, "pending": 0, "bonus": 0}
    b.update({k: int(v) for k, v in rows})
    b["total"] = b["earned"] + b["bonus"]      # pending is NOT counted until it is verified
    return b


def _apply_to_employee(db: Session, user_id: int, bucket: str, amount: int) -> None:
    """Employee.xp / level stay the single number the app already shows = earned + bonus (never pending).
    It is changed by exactly the amount of each ledger row, so ledger and cache cannot drift apart."""
    if bucket == "pending":
        return
    emp = db.scalar(select(Employee).where(Employee.user_id == user_id))
    if emp is None:
        return
    emp.xp = max((emp.xp or 0) + amount, 0)
    emp.level = level_for_xp(emp.xp)


def _add(db: Session, user_id: int, bucket: str, kind: str, amount: int, *, log_id=None, group=None, reason="",
         details=None, actor: User | None = None, key: str | None = None) -> XpTransaction | None:
    if key:
        prior = db.scalar(select(XpTransaction).where(XpTransaction.idempotency_key == key))
        if prior:
            return None          # same event replayed (offline retry): never double-award
    row = XpTransaction(user_id=user_id, bucket=bucket, kind=kind, amount=amount, production_log_id=log_id,
                        group_id=group, reason=reason, details=details or {}, created_by=actor.id if actor else None,
                        idempotency_key=key)
    db.add(row)
    db.flush()
    _apply_to_employee(db, user_id, bucket, amount)
    return row


def post_external(db: Session, user_id: int, bucket: str, amount: int, reason: str, actor: User | None = None,
                  key: str | None = None) -> XpTransaction | None:
    """For the older XP paths (admin activity XP, owner-given bonus XP, achievement rewards): same ledger, same cache."""
    return _add(db, user_id, bucket, "bonus" if amount > 0 else "adjustment", amount, reason=reason, actor=actor, key=key)


def compute_for_update(db: Session, user: User, step, completed: int, rejected: int, rework: int, on_time: bool,
                       team: float | None = None):
    """-> (xp, details, pending). legacy mode = the V2.2 formula, unchanged; adaptive = weighted engine."""
    from app.services.xp import xp_for_update
    from app.services.xp_engine import compute_xp
    cx = step.process.complexity
    if get_mode(db) == "order":      # v3.1: no XP for individual part updates; XP is paid at order-stage milestones (services/order_xp.py)
        return 0, {"mode": "order", "note": "XP is awarded when the order stage is completed"}, False
    if get_mode(db) == "legacy":
        return xp_for_update(max(completed, 0), rejected, cx, on_time), \
            {"mode": "legacy", "good": max(completed, 0), "rejected": rejected, "complexity": cx, "on_time": on_time}, False
    cfg = get_config(db)
    from app.services import performance as perf
    r = compute_xp(max(completed, 0), rejected, max(rework, 0), cx, cfg,
                   productivity=perf.productivity(db, step, user.id, max(completed, 0) + max(rejected, 0)),
                   consistency=perf.consistency(db, user.id), team=team)
    r["mode"] = "adaptive"
    return r["xp"], r, cfg["require_verification"]


def record_award(db: Session, user: User, log_id: int, xp: int, details: dict, pending: bool,
                 split: list[tuple[int, int]] | None = None) -> None:
    """Called once per production log. Owner never earns XP (V2.2 rule). With a manager-set contribution plan the
    XP is divided between the contributors (largest-remainder, so the parts add up exactly) instead of going
    entirely to whoever typed the update."""
    if xp == 0:
        return
    if split:
        from app.services.skills import split_amount
        for uid, amt in split_amount(xp, split).items():
            u = db.get(User, uid)
            if amt == 0 or u is None or u.role.name in NON_FLOOR_ROLES:
                continue
            share = dict(split)[uid]
            _add(db, uid, "pending" if pending else "earned", "award", amt, log_id=log_id,
                 details={**details, "split_share": share, "entered_by": user.id},
                 reason=f"Shared task ({share}% contribution)" + (" - awaiting verification" if pending else ""),
                 key=f"log:{log_id}:award:{uid}")
        return
    if user.role.name in NON_FLOOR_ROLES:
        return
    _add(db, user.id, "pending" if pending else "earned", "award", xp, log_id=log_id, details=details,
         reason="Verified production" if not pending else "Awaiting quality verification",
         key=f"log:{log_id}:award")


def release_pending(db: Session, log_id: int, verifier: User) -> int:
    """Quality verification: moves this log's pending XP into earned. Idempotent."""
    rows = db.scalars(select(XpTransaction).where(XpTransaction.production_log_id == log_id,
                                                  XpTransaction.bucket == "pending")).all()
    if sum(r.amount for r in rows) <= 0:
        return 0
    total, g = 0, str(uuid.uuid4())
    per_user: dict[int, int] = {}
    for r in rows:
        per_user[r.user_id] = per_user.get(r.user_id, 0) + r.amount
    for uid, amt in per_user.items():
        if amt <= 0:
            continue
        made = _add(db, uid, "pending", "release", -amt, log_id=log_id, group=g, actor=verifier,
                    reason="Quality verified", key=f"log:{log_id}:release:{uid}")
        if made is None:
            continue
        _add(db, uid, "earned", "release", amt, log_id=log_id, group=g, actor=verifier, reason="Quality verified")
        total += amt
    if total:
        audit(db, verifier, "xp.verify", "production_logs", log_id, {"xp": total})
    return total


def award_for_log(db: Session, log_id: int) -> int:
    return int(db.scalar(select(func.coalesce(func.sum(XpTransaction.amount), 0))
                         .where(XpTransaction.production_log_id == log_id,
                                XpTransaction.kind.in_(("award", "reversal")))) or 0)


def adjust(db: Session, actor: User, user_id: int, bucket: str, amount: int, reason: str) -> XpTransaction:
    """Manual, audited adjustment. Needs a reason; the balance can never be pushed below zero; owner has no XP."""
    if bucket not in ("earned", "bonus"):
        raise HTTPException(422, "bucket must be earned or bonus")
    if amount == 0:
        raise HTTPException(422, "amount cannot be 0")
    if len((reason or "").strip()) < 5:
        raise HTTPException(422, "A reason of at least 5 characters is required")
    target = db.get(User, user_id)
    if target is None or not target.is_active:
        raise HTTPException(404, "User not found")
    if target.role.name in NON_FLOOR_ROLES:
        raise HTTPException(409, "The owner does not earn XP")
    if target.id == actor.id and actor.role.name != "owner":
        raise HTTPException(403, "You cannot adjust your own XP")
    cur = balances(db, user_id)
    if cur[bucket] + amount < 0:
        raise HTTPException(409, f"This would take {bucket} XP below zero (currently {cur[bucket]})")
    kind = "bonus" if bucket == "bonus" and amount > 0 else "adjustment"
    row = _add(db, user_id, bucket, kind, amount, reason=reason.strip(), actor=actor)
    audit(db, actor, "xp.adjust", "users", user_id, {"bucket": bucket, "amount": amount, "reason": reason.strip()})
    return row


def history(db: Session, user_id: int, limit: int = 100, offset: int = 0) -> list[dict]:
    rows = db.scalars(select(XpTransaction).where(XpTransaction.user_id == user_id)
                      .order_by(XpTransaction.id.desc()).limit(limit).offset(offset)).all()
    return [{"id": r.id, "bucket": r.bucket, "kind": r.kind, "amount": r.amount, "reason": r.reason,
             "production_log_id": r.production_log_id, "details": r.details, "created_by": r.created_by,
             "created_at": r.created_at} for r in rows]
