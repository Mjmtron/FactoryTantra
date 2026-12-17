"""XP rules that touch the database (the pure formulas stay in services/xp.py).

* The OWNER never earns XP, levels, rank or streaks (nobody ranks the boss). `xp_enabled(user)` is the single check.
* ADMINISTRATORS earn a little XP for management work: assigning a task and updating stock. Every award is an
  append-only `xp_awards` row (awarded_by NULL = automatic) so it can be audited, and a daily cap stops farming
  (e.g. re-assigning the same task back and forth, or posting hundreds of 1-sheet adjustments).
Tune the numbers here.
"""
from datetime import datetime, timezone
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models import Employee, User, XpAward
from app.services.xp import level_for_xp
from app.core.permissions import NON_FLOOR_ROLES

ADMIN_ASSIGN_XP = 5            # per task assigned / reassigned to someone
ADMIN_STOCK_XP = 3             # per manual stock update (add / remove / adjust / issue / return / transfer ...)
ADMIN_DAILY_AUTO_CAP = 150     # most automatic management XP one administrator can collect per day


def xp_enabled(user: User) -> bool:
    return user.role.name not in NON_FLOOR_ROLES


def _start_of_day() -> datetime:
    now = datetime.now(timezone.utc)
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def award_admin_activity(db: Session, user: User | None, kind: str, detail: str = "") -> int:
    """Give an administrator XP for management work. Returns the XP granted (0 = not eligible / cap reached)."""
    if user is None or user.role.name != "admin" or not user.is_active:
        return 0
    amount = {"assign": ADMIN_ASSIGN_XP, "stock": ADMIN_STOCK_XP}.get(kind, 0)
    if amount <= 0:
        return 0
    got = db.scalar(select(func.coalesce(func.sum(XpAward.amount), 0))
                    .where(XpAward.user_id == user.id, XpAward.awarded_by.is_(None),
                           XpAward.created_at >= _start_of_day())) or 0
    amount = min(amount, ADMIN_DAILY_AUTO_CAP - int(got))
    if amount <= 0:
        return 0
    emp = db.scalar(select(Employee).where(Employee.user_id == user.id))
    if emp is None:
        emp = Employee(user_id=user.id)
        db.add(emp)
        db.flush()
    label = "Assigned task" if kind == "assign" else "Updated stock"
    db.add(XpAward(user_id=user.id, amount=amount, reason=(f"{label}: {detail}" if detail else label)[:300], awarded_by=None))
    from app.services.xp_ledger import post_external   # ledger + cache move together
    post_external(db, user.id, "bonus", amount, (f"{label}: {detail}" if detail else label)[:300])
    return amount
