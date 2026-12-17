"""Owner dashboard, progress breakdowns, gamification stats and leaderboards."""
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.api.deps import current_user, require
from app.core.db import get_db
from app.models import (XpAward, Achievement, Company, Component, ComponentProcess, Department, Employee, InventoryItem, Machine,
                        Order, ProductionLog, Role, Suborder, User, UserAchievement)
from app.services.xp import level_for_xp, xp_to_next_level
from app.core.permissions import NON_FLOOR_ROLES

router = APIRouter(tags=["dashboard"])
DAILY_GOAL_PIECES = 50  # simple default "daily mission"; change here (see Feature Modification Guide)


def _start_of_day():
    return datetime.combine(date.today(), time.min, tzinfo=timezone.utc)


def _eff(c: Component) -> int:
    return max(c.required_qty - c.written_off_qty, 0)


def _state(c: Component) -> str:
    if c.completed_qty >= _eff(c):
        return "completed"
    if c.completed_qty > 0 or any(s.started_at for s in c.steps):
        return "in_production"
    return "pending"


def _active_components(db: Session):
    q = (select(Component, Suborder, Order).join(Suborder, Component.suborder_id == Suborder.id)
         .join(Order, Suborder.order_id == Order.id).where(Order.status.notin_(("cancelled", "removed"))))
    return db.execute(q).unique().all()


@router.get("/dashboard/owner")
def owner_dashboard(db: Session = Depends(get_db, scope="function"), _=Depends(require("dashboard.owner"))):
    today = date.today()
    rows = _active_components(db)
    comps = [r[0] for r in rows]
    orders = {r[2].id: r[2] for r in rows}
    for o in db.scalars(select(Order).where(Order.status.notin_(("cancelled", "removed")))).unique():
        orders.setdefault(o.id, o)
    states = defaultdict(int)
    for c in comps:
        states[_state(c)] += 1
    active = [o for o in orders.values() if o.status in ("open", "in_progress")]
    delayed = [o for o in active if o.expected_delivery and o.expected_delivery < today]
    items = db.scalars(select(InventoryItem).where(InventoryItem.is_archived.is_(False))).unique().all()
    low = [i for i in items if i.min_stock > 0 and i.available_quantity <= i.min_stock]
    machines = defaultdict(int)
    for m in db.scalars(select(Machine).where(Machine.is_active.is_(True))):
        machines[m.status] += 1
    sod = _start_of_day()
    activity = db.execute(select(ProductionLog.user_id, func.sum(ProductionLog.completed_delta),
                                 func.sum(ProductionLog.rejected_delta), func.max(ProductionLog.created_at))
                          .where(ProductionLog.created_at >= sod).group_by(ProductionLog.user_id)).all()
    names = {u.id: u.full_name for u in db.scalars(select(User)).unique()}
    return {
        "active_orders": len(active), "total_components": len(comps),
        "completed_components": states["completed"], "components_in_production": states["in_production"],
        "pending_components": states["pending"],
        "delayed_orders": [{"id": o.id, "order_number": o.order_number, "company": o.company.name,
                            "expected_delivery": o.expected_delivery,
                            "days_late": (today - o.expected_delivery).days} for o in delayed],
        "inventory": {"items": len(items), "low_stock_count": len(low),
                      "shortages": [{"id": i.id, "name": i.name, "available": i.available_quantity,
                                     "min_stock": i.min_stock, "unit": i.unit} for i in low]},
        "machines": dict(machines),
        "employee_activity_today": [{"user_id": uid, "name": names.get(uid), "completed": int(done or 0),
                                     "rejected": int(rej or 0), "last_update": last} for uid, done, rej, last in activity],
        "department_performance_today": _dept_perf(db, sod)}


def _dept_perf(db: Session, since: datetime):
    q = (select(Department.name, func.coalesce(func.sum(ProductionLog.completed_delta), 0),
                func.coalesce(func.sum(ProductionLog.rejected_delta), 0))
         .select_from(Department).join(Employee, Employee.department_id == Department.id)
         .join(User, User.id == Employee.user_id).join(Role, Role.id == User.role_id)
         .join(ProductionLog, ProductionLog.user_id == Employee.user_id).where(ProductionLog.created_at >= since, Role.name.notin_(NON_FLOOR_ROLES))
         .group_by(Department.name))
    return [{"department": n, "completed": int(c), "rejected": int(r)} for n, c, r in db.execute(q)]


@router.get("/dashboard/progress")
def progress_breakdown(by: str, order_id: int | None = None, db: Session = Depends(get_db, scope="function"),
                       _=Depends(require("dashboard.owner"))):
    """by = order | company | suborder | component | employee | department | stage"""
    if by in ("order", "company", "suborder", "component"):
        groups = defaultdict(lambda: {"required": 0, "completed": 0, "components": 0, "label": ""})
        for c, s, o in _active_components(db):
            if order_id and o.id != order_id:
                continue
            key, label = {"order": (o.id, o.order_number), "company": (o.company_id, o.company.name),
                          "suborder": (s.id, s.suborder_number), "component": (c.id, f"{c.name} ({c.drawing_number})")}[by]
            g = groups[key]
            g["label"], g["components"] = label, g["components"] + 1
            g["required"] += _eff(c)
            g["completed"] += min(c.completed_qty, _eff(c))
        return [{"id": k, **g, "progress_pct": round(100 * g["completed"] / g["required"], 1) if g["required"] else 0.0}
                for k, g in groups.items()]
    if by == "stage":
        q = (select(ComponentProcess).join(Component).join(Suborder).join(Order)
             .where(ComponentProcess.is_enabled.is_(True), Order.status.notin_(("cancelled", "removed"))))
        if order_id:
            q = q.where(Suborder.order_id == order_id)
        groups = defaultdict(lambda: {"required": 0, "completed": 0, "tasks": 0, "seq": 0})
        for s in db.scalars(q).unique():
            g = groups[s.process.name]
            g["seq"], g["tasks"] = s.process.default_sequence, g["tasks"] + 1
            g["required"] += s.effective_required
            g["completed"] += min(s.completed_qty, s.effective_required)
        return [{"stage": k, **g, "progress_pct": round(100 * g["completed"] / g["required"], 1) if g["required"] else 0.0}
                for k, g in sorted(groups.items(), key=lambda kv: kv[1]["seq"])]
    if by in ("employee", "department"):
        q = (select(User.id, User.full_name, func.count(ComponentProcess.id),
                    func.coalesce(func.sum(ComponentProcess.completed_qty), 0),
                    func.coalesce(func.sum(ComponentProcess.required_qty), 0))
             .join(ComponentProcess, ComponentProcess.assigned_user_id == User.id).group_by(User.id, User.full_name))
        rows = db.execute(q).all()
        if by == "employee":
            return [{"user_id": i, "name": n, "tasks": t, "completed": int(c), "required": int(r),
                     "progress_pct": round(100 * c / r, 1) if r else 0.0} for i, n, t, c, r in rows]
        dept_of = {e.user_id: (e.department.name if e.department else "Unassigned") for e in db.scalars(select(Employee)).unique()}
        g = defaultdict(lambda: {"tasks": 0, "completed": 0, "required": 0})
        for i, n, t, c, r in rows:
            d = g[dept_of.get(i, "Unassigned")]
            d["tasks"] += t; d["completed"] += int(c); d["required"] += int(r)
        return [{"department": k, **v, "progress_pct": round(100 * v["completed"] / v["required"], 1) if v["required"] else 0.0}
                for k, v in g.items()]
    raise HTTPException(422, "by must be one of order, company, suborder, component, employee, department, stage")


@router.get("/me/stats")
def my_stats(db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    emp = user.employee
    sod = _start_of_day()
    today_done = db.scalar(select(func.coalesce(func.sum(ProductionLog.completed_delta), 0))
                           .where(ProductionLog.user_id == user.id, ProductionLog.created_at >= sod)) or 0
    open_q = select(func.count()).select_from(ComponentProcess).where(ComponentProcess.assigned_user_id == user.id)
    tasks = {"pending": db.scalar(open_q.where(ComponentProcess.status.in_(["not_started", "assigned"]))),
             "current": db.scalar(open_q.where(ComponentProcess.status.in_(
                 ["in_progress", "partially_completed", "rework_required", "on_hold", "blocked"]))),
             "completed": db.scalar(open_q.where(ComponentProcess.status == "completed"))}
    ach = db.execute(select(Achievement.code, Achievement.title, UserAchievement.earned_at)
                     .join(UserAchievement, UserAchievement.achievement_id == Achievement.id)
                     .where(UserAchievement.user_id == user.id)).all()
    xp_on = user.role.name not in NON_FLOOR_ROLES
    xp = (emp.xp if emp else 0) if xp_on else 0
    return {"xp_enabled": xp_on, "name": user.full_name, "department": emp.department.name if emp and emp.department else None,
            "workstation": emp.workstation if emp else "", "xp": xp, "level": level_for_xp(xp),
            "xp_to_next_level": xp_to_next_level(xp), "streak_days": (emp.streak_days if emp else 0) if xp_on else 0,
            "daily_goal": DAILY_GOAL_PIECES, "today_completed": int(today_done),
            "daily_progress_pct": min(round(100 * today_done / DAILY_GOAL_PIECES), 100), "tasks": tasks,
            "achievements": [{"code": c, "title": t, "earned_at": a} for c, t, a in ach]}


@router.get("/leaderboard")
def leaderboard(period: str = "week", scope: str = "employee", db: Session = Depends(get_db, scope="function"), _=Depends(current_user)):
    since = {"day": _start_of_day(), "week": _start_of_day() - timedelta(days=7),
             "month": _start_of_day() - timedelta(days=30), "all": datetime(2000, 1, 1, tzinfo=timezone.utc)}.get(period)
    if since is None or scope not in ("employee", "department"):
        raise HTTPException(422, "period: day|week|month|all, scope: employee|department")
    bonus = dict(db.execute(select(XpAward.user_id, func.sum(XpAward.amount)).where(XpAward.created_at >= since)
                            .group_by(XpAward.user_id)).all())
    if scope == "employee":
        q = (select(User.id, User.full_name, func.coalesce(func.sum(ProductionLog.xp_awarded), 0),
                    func.coalesce(func.sum(ProductionLog.completed_delta), 0))
             .outerjoin(ProductionLog, (ProductionLog.user_id == User.id) & (ProductionLog.created_at >= since))
             .join(Role, Role.id == User.role_id)
             .where(User.is_active.is_(True), Role.name.notin_(NON_FLOOR_ROLES)).group_by(User.id, User.full_name))
        rows = [(u, n, int(x or 0) + int(bonus.get(u, 0)), int(pcs or 0), int(bonus.get(u, 0)))
                for u, n, x, pcs in db.execute(q) if (x or pcs or bonus.get(u))]
        rows.sort(key=lambda r: -r[2])
        return [{"rank": i, "user_id": u, "name": n, "xp": x, "pieces": p, "bonus_xp": b}
                for i, (u, n, x, p, b) in enumerate(rows[:50], start=1)]
    q = (select(Department.name, func.sum(ProductionLog.xp_awarded), func.sum(ProductionLog.completed_delta))
         .select_from(Department).join(Employee, Employee.department_id == Department.id)
         .join(ProductionLog, ProductionLog.user_id == Employee.user_id).where(ProductionLog.created_at >= since)
         .group_by(Department.name).order_by(func.sum(ProductionLog.xp_awarded).desc()))
    return [{"rank": i, "department": n, "xp": int(x or 0), "pieces": int(p or 0)} for i, (n, x, p) in enumerate(db.execute(q), start=1)]
