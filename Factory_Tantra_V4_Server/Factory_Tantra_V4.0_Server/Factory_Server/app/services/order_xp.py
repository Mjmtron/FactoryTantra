"""v3.1 ORDER-BASED XP. XP belongs to a company order and to meaningful, verified milestones - never to a part count.

MILESTONE  = one (order, process) stage that is COMPLETE: every eligible, non-cancelled, enabled part has finished that process.
POOL       = base x process complexity x size factor x quality factor x on-time factor      (all configurable, see DEFAULT)
  size factor    = 1 + min(size_cap - 1, size_log_weight x log10(parts))   -> 1 part = 1.0, 10 parts = 1.5, 100 parts = 2.0 (cap)
                   So an order of 100 parts is worth about TWICE an order of one part, never 100 times.
  quality factor = good / (good + rejected) of the stage's production logs
  on-time factor = on_time_bonus when the order is not past its delivery date
SHARES     = split between the people who really worked on the stage, by pieces they logged (largest remainder: parts add up exactly).
             A person who only viewed the task or received a notification has no production log and earns nothing.
ONCE       = an event_key on order_events (xp:<order>:<process>) and a unique (order, process, user) row make the award happen
             at most once. Re-opening and re-completing a stage, rework, repeated or replayed updates cannot pay again.
CANCELLED  = no XP for cancelled / removed orders. The owner never earns XP (V2.2 rule).
SLOW       = low base, a small size cap and a per-employee daily cap. Levels still follow the existing curve (L2 = 100 XP ...).
Ledger     = the existing append-only xp_transactions (idempotency key ordxp:<order>:<process>:<user>); order_xp_awards keeps the why.
"""
import copy
import json
import math
from datetime import date, datetime, timezone
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models import (ComponentProcess, Component, Employee, Order, OrderEvent, OrderXpAward, Process, ProductionLog, Suborder, User)
from app.services.settings import get_setting, set_setting
from app.core.permissions import NON_FLOOR_ROLES

CONFIG_KEY = "order_xp_config"
DEFAULT = {
    "base": 6,                 # XP of a one-part order at complexity 1
    "size_log_weight": 0.5,    # growth with the NUMBER OF PARTS (logarithmic, so big orders never explode)
    "size_cap": 2.0,           # largest size factor
    "on_time_bonus": 1.1,      # x1.1 when delivered/handled on or before the delivery date
    "daily_cap": 120,          # most order-milestone XP one employee can collect per day
    "min_pieces_share_pct": 0, # contributors below this share of the pieces get no XP (0 = everyone who worked)
}


def validate(cfg: dict | None) -> dict:
    out = copy.deepcopy(DEFAULT)
    for k, v in (cfg or {}).items():
        if k not in out:
            raise ValueError(f"Unknown setting: {k}")
        out[k] = v
    if not 0 <= float(out["base"]) <= 100:
        raise ValueError("base must be between 0 and 100")
    if not 0 <= float(out["size_log_weight"]) <= 2:
        raise ValueError("size_log_weight must be between 0 and 2")
    if not 1 <= float(out["size_cap"]) <= 5:
        raise ValueError("size_cap must be between 1 and 5")
    if not 1 <= float(out["on_time_bonus"]) <= 2:
        raise ValueError("on_time_bonus must be between 1 and 2")
    if not 0 <= int(out["daily_cap"]) <= 10000:
        raise ValueError("daily_cap must be between 0 and 10000")
    if not 0 <= float(out["min_pieces_share_pct"]) < 100:
        raise ValueError("min_pieces_share_pct must be below 100")
    return out


def get_config(db: Session) -> dict:
    raw = get_setting(db, CONFIG_KEY, "")
    try:
        return validate(json.loads(raw)) if raw else validate({})
    except (ValueError, TypeError):
        return validate({})          # a damaged setting must never stop production


def set_config(db: Session, cfg: dict) -> dict:
    full = validate(cfg)
    set_setting(db, CONFIG_KEY, json.dumps(full))
    return full


def size_factor(parts: int, cfg: dict) -> float:
    if parts <= 1:
        return 1.0
    return 1.0 + min(float(cfg["size_cap"]) - 1.0, float(cfg["size_log_weight"]) * math.log10(parts))


def pool_xp(cfg: dict, complexity: int, parts: int, good: int, rejected: int, on_time: bool) -> tuple[int, dict]:
    quality = good / (good + rejected) if (good + rejected) else 1.0
    sf = size_factor(parts, cfg)
    xp = float(cfg["base"]) * max(complexity, 1) * sf * quality * (float(cfg["on_time_bonus"]) if on_time else 1.0)
    return max(int(round(xp)), 0), {"base": cfg["base"], "complexity": max(complexity, 1), "parts": parts, "size_factor": round(sf, 4),
                                    "quality": round(quality, 4), "on_time": on_time}


def split_largest_remainder(total: int, weights: dict[int, int]) -> dict[int, int]:
    s = sum(weights.values())
    if total <= 0 or s <= 0:
        return {k: 0 for k in weights}
    raw = {k: total * w / s for k, w in weights.items()}
    out = {k: int(math.floor(v)) for k, v in raw.items()}
    left = total - sum(out.values())
    for k in sorted(weights, key=lambda k: (-(raw[k] - out[k]), -weights[k], k))[:left]:
        out[k] += 1
    return out


def contributions(db: Session, order_id: int, process_id: int) -> dict[int, dict]:
    """{user_id: {pieces, parts}} from the production logs of this stage (positive completed pieces only)."""
    rows = db.execute(
        select(ProductionLog.user_id, func.coalesce(func.sum(ProductionLog.completed_delta), 0),
               func.count(func.distinct(ComponentProcess.component_id)))
        .join(ComponentProcess, ComponentProcess.id == ProductionLog.component_process_id)
        .join(Component, Component.id == ComponentProcess.component_id).join(Suborder, Suborder.id == Component.suborder_id)
        .where(Suborder.order_id == order_id, ComponentProcess.process_id == process_id, ProductionLog.completed_delta > 0)
        .group_by(ProductionLog.user_id)).all()
    return {uid: {"pieces": int(p), "parts": int(n)} for uid, p, n in rows}


def _quality_totals(db: Session, order_id: int, process_id: int) -> tuple[int, int]:
    good, bad = db.execute(
        select(func.coalesce(func.sum(ProductionLog.completed_delta), 0), func.coalesce(func.sum(ProductionLog.rejected_delta), 0))
        .join(ComponentProcess, ComponentProcess.id == ProductionLog.component_process_id)
        .join(Component, Component.id == ComponentProcess.component_id).join(Suborder, Suborder.id == Component.suborder_id)
        .where(Suborder.order_id == order_id, ComponentProcess.process_id == process_id)).one()
    return max(int(good), 0), max(int(bad), 0)


def _today_start() -> datetime:
    return datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)


def award_stage(db: Session, order: Order, process: Process, parts: int, actor: User | None) -> dict:
    """Pay the milestone once. Returns {awarded: bool, reason, pool, shares:{user_id: xp}}. Safe to call any number of times."""
    from app.services import xp_ledger
    from app.services.notify import notify_users
    if xp_ledger.get_mode(db) != "order":
        return {"awarded": False, "reason": "xp mode is not 'order'", "pool": 0, "shares": {}}
    if order.status in ("cancelled", "removed"):
        return {"awarded": False, "reason": "order cancelled", "pool": 0, "shares": {}}
    key = f"xp:{order.id}:{process.id}"
    if db.scalar(select(OrderEvent.id).where(OrderEvent.event_key == key)):
        return {"awarded": False, "reason": "already awarded for this order stage", "pool": 0, "shares": {}}
    cfg = get_config(db)
    contrib = contributions(db, order.id, process.id)
    owners = {u.id for u in db.scalars(select(User).where(User.id.in_(list(contrib) or [0]))) if u.role.name in NON_FLOOR_ROLES}
    contrib = {u: c for u, c in contrib.items() if u not in owners}
    total_pieces = sum(c["pieces"] for c in contrib.values())
    floor = float(cfg["min_pieces_share_pct"])
    if floor and total_pieces:
        contrib = {u: c for u, c in contrib.items() if 100.0 * c["pieces"] / total_pieces >= floor}
        total_pieces = sum(c["pieces"] for c in contrib.values())
    good, bad = _quality_totals(db, order.id, process.id)
    on_time = order.expected_delivery is None or date.today() <= order.expected_delivery
    pool, factors = pool_xp(cfg, process.complexity, parts, good, bad, on_time)
    db.add(OrderEvent(order_id=order.id, process_id=process.id, kind="xp_awarded", actor_user_id=actor.id if actor else None,
                      whole_order=False, event_key=key,
                      summary={"pool": pool, "contributors": len(contrib), "factors": factors},
                      remarks=f"XP pool {pool} for {process.name}"))
    db.flush()
    if not contrib or pool <= 0:
        return {"awarded": False, "reason": "no contributor with logged production" if not contrib else "pool is zero",
                "pool": pool, "shares": {}}
    shares = split_largest_remainder(pool, {u: c["pieces"] for u, c in contrib.items()})
    paid: dict[int, int] = {}
    for uid, amount in shares.items():
        got = int(db.scalar(select(func.coalesce(func.sum(OrderXpAward.xp), 0)).where(
            OrderXpAward.user_id == uid, OrderXpAward.created_at >= _today_start())) or 0)
        amount = min(amount, max(int(cfg["daily_cap"]) - got, 0))
        pct = round(100.0 * contrib[uid]["pieces"] / total_pieces, 2) if total_pieces else 0
        db.add(OrderXpAward(order_id=order.id, process_id=process.id, user_id=uid, share_pct=pct, pieces=contrib[uid]["pieces"],
                            parts=contrib[uid]["parts"], xp=amount,
                            details={**factors, "pool": pool, "capped": amount < shares[uid]}))
        if amount > 0:
            xp_ledger._add(db, uid, "earned", "award", amount, reason=f"Order {order.order_number} - {process.name} completed",
                           details={"mode": "order", "order_id": order.id, "process_id": process.id, "pool": pool, "share_pct": pct},
                           key=f"ordxp:{order.id}:{process.id}:{uid}")
            paid[uid] = amount
            notify_users(db, [uid], "xp_award", f"+{amount} XP: {process.name} completed",
                         f"{order.company.name if order.company else ''} - order {order.order_number}",
                         {"order_id": order.id, "process_id": process.id, "xp": amount})
    db.flush()
    return {"awarded": bool(paid), "reason": "", "pool": pool, "shares": paid}
