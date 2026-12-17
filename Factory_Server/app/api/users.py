"""User/employee, role, permission and department administration."""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.api.auth import user_out
from app.api.deps import current_user, perms_of, require
from app.core.db import get_db
from app.core.security import hash_password
from sqlalchemy import func
from app.models import (Attachment, AuditLog, ComponentProcess, Department, Employee, InventoryTransaction, JobTitle,
                        MachineDowntime, MachineMaintenance, Permission, ProductionLog, Role, User, UserSession,
                        WorkflowHistory, XpAward)
from app.schemas.auth import AwardIn, RoleCreate, RolePermsIn, UserCreate, UserUpdate
from app.services.audit import audit
from app.services.events import emit
from app.services.notify import notify_permission, notify_users
from app.services.xp import level_for_xp

router = APIRouter(tags=["users"])


def _role(db, name) -> Role:
    r = db.scalar(select(Role).where(Role.name == name))
    if not r:
        raise HTTPException(422, f"Unknown role '{name}'")
    return r


def _guard_rank(actor: User, target_rank: int):
    """Nobody may create/modify an account at or above their own rank, except the owner (rank 100)."""
    if actor.role.rank < 100 and target_rank >= actor.role.rank:
        raise HTTPException(403, "You cannot manage accounts at or above your own role")


@router.get("/users")
def list_users(active: bool | None = None, db: Session = Depends(get_db, scope="function"), _=Depends(require("employees.read"))):
    q = select(User).order_by(User.full_name)
    if active is not None:
        q = q.where(User.is_active.is_(active))
    return [user_out(u) for u in db.scalars(q).unique()]


@router.post("/users", status_code=201)
def create_user(body: UserCreate, db: Session = Depends(get_db, scope="function"), actor: User = Depends(require("employees.write"))):
    role = _role(db, body.role)
    _guard_rank(actor, role.rank)
    if db.scalar(select(User).where(User.username == body.username)):
        raise HTTPException(409, "Username already exists")
    if body.department_id and not db.get(Department, body.department_id):
        raise HTTPException(422, "Department not found")
    u = User(username=body.username, password_hash=hash_password(body.password), full_name=body.full_name,
             role_id=role.id, must_change_password=True)
    if body.job_title_id and not db.get(JobTitle, body.job_title_id):
        raise HTTPException(422, "Job title not found")
    u.employee = Employee(department_id=body.department_id, workstation=body.workstation, phone=body.phone,
                          job_title_id=body.job_title_id)
    db.add(u)
    db.flush()
    audit(db, actor, "user.create", "user", u.id, {"role": role.name})
    if body.job_title_id or body.department_id:
        from app.services.assignment import maybe_assign_pending
        maybe_assign_pending(db, actor)       # a new employee can pick up work that was waiting for their skill
    return user_out(u)


@router.patch("/users/{uid}")
def update_user(uid: int, body: UserUpdate, db: Session = Depends(get_db, scope="function"),
                actor: User = Depends(require("employees.write"))):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "User not found")
    _guard_rank(actor, u.role.rank)
    d = body.model_dump(exclude_unset=True)
    if "role" in d:
        r = _role(db, d["role"])
        _guard_rank(actor, r.rank)
        u.role_id = r.id
    if "full_name" in d:
        u.full_name = d["full_name"]
    if d.get("username") and d["username"] != u.username:
        if db.scalar(select(User).where(User.username == d["username"], User.id != u.id)):
            raise HTTPException(409, "Username already exists")
        u.username = d["username"]
    if "job_title_id" in d:
        if d["job_title_id"] is not None and not db.get(JobTitle, d["job_title_id"]):
            raise HTTPException(422, "Job title not found")
    if "password" in d and d["password"]:
        u.password_hash = hash_password(d["password"])
        u.must_change_password = True
    e = u.employee or Employee(user_id=u.id)
    u.employee = e
    for f in ("department_id", "workstation", "phone", "job_title_id"):
        if f in d:
            setattr(e, f, d[f])
    audit(db, actor, "user.update", "user", u.id, {k: v for k, v in d.items() if k != "password"})
    if d.get("password"):  # a reset ends every existing session of that account
        now = datetime.now(timezone.utc)
        for sess in db.scalars(select(UserSession).where(UserSession.user_id == u.id, UserSession.revoked_at.is_(None))):
            sess.revoked_at = now
    db.flush()
    db.refresh(u)
    if u.employee:
        db.refresh(u.employee)
    if "job_title_id" in d or "department_id" in d:
        from app.services.assignment import maybe_assign_pending
        maybe_assign_pending(db, actor)
    return user_out(u)


@router.post("/users/{uid}/deactivate")
def deactivate(uid: int, db: Session = Depends(get_db, scope="function"), actor: User = Depends(require("users.deactivate"))):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "User not found")
    if u.id == actor.id:
        raise HTTPException(409, "You cannot deactivate your own account")
    _guard_rank(actor, u.role.rank)
    u.is_active = False
    now = datetime.now(timezone.utc)
    for s in db.scalars(select(UserSession).where(UserSession.user_id == u.id, UserSession.revoked_at.is_(None))):
        s.revoked_at = now  # kills every token immediately (deps.current_user checks the session)
    audit(db, actor, "user.deactivate", "user", u.id)
    emit(db, "session.revoked", {"user_id": u.id}, users=[u.id])
    # Their unfinished tasks go back to the pool (and are re-assigned automatically if that option is on).
    open_steps = db.scalars(select(ComponentProcess).where(ComponentProcess.assigned_user_id == u.id,
                                                           ComponentProcess.status.notin_(("completed", "cancelled")))).all()
    for st in open_steps:
        st.assigned_user_id = None
        if st.status == "assigned" and not st.started_at:
            st.status = "not_started"
    if open_steps:
        db.flush()
        from app.services.assignment import auto_assign
        from app.services.settings import auto_assign_enabled
        if auto_assign_enabled(db):
            auto_assign(db, actor, open_steps)
        notify_permission(db, "tasks.assign", "tasks_released", f"{len(open_steps)} task(s) released from {u.full_name}",
                          "The account was deactivated; check the assignments.", {"user_id": u.id})
    return user_out(u)


@router.post("/users/{uid}/reactivate")
def reactivate(uid: int, db: Session = Depends(get_db, scope="function"), actor: User = Depends(require("users.deactivate"))):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "User not found")
    _guard_rank(actor, u.role.rank)
    u.is_active = True
    audit(db, actor, "user.reactivate", "user", u.id)
    return user_out(u)


# ---- roles & permissions -----------------------------------------------------------------------
@router.get("/roles")
def list_roles(db: Session = Depends(get_db, scope="function"), _=Depends(require("employees.read"))):
    return [{"id": r.id, "name": r.name, "rank": r.rank, "is_system": r.is_system,
             "permissions": sorted(p.code for p in r.permissions)} for r in db.scalars(select(Role).order_by(Role.rank.desc()))]


@router.get("/permissions")
def list_permissions(db: Session = Depends(get_db, scope="function"), _=Depends(require("system.configure"))):
    return [{"code": p.code, "description": p.description} for p in db.scalars(select(Permission).order_by(Permission.code))]


@router.post("/roles", status_code=201)
def create_role(body: RoleCreate, db: Session = Depends(get_db, scope="function"), actor: User = Depends(require("system.configure"))):
    if db.scalar(select(Role).where(Role.name == body.name)):
        raise HTTPException(409, "Role already exists")
    perms = db.scalars(select(Permission).where(Permission.code.in_(body.permissions))).all()
    if len(perms) != len(set(body.permissions)):
        raise HTTPException(422, "Unknown permission code in list")
    r = Role(name=body.name, rank=body.rank, permissions=list(perms))
    db.add(r)
    audit(db, actor, "role.create", "role", body.name)
    db.flush()
    return {"id": r.id, "name": r.name, "rank": r.rank, "permissions": sorted(body.permissions)}


@router.put("/roles/{rid}/permissions")
def set_role_permissions(rid: int, body: RolePermsIn, db: Session = Depends(get_db, scope="function"),
                         actor: User = Depends(require("system.configure"))):
    role = db.get(Role, rid)
    if not role:
        raise HTTPException(404, "Role not found")
    if role.name == "owner":
        raise HTTPException(409, "The owner role always keeps every permission")
    perms = db.scalars(select(Permission).where(Permission.code.in_(body.permissions))).all()
    if len(perms) != len(set(body.permissions)):
        raise HTTPException(422, "Unknown permission code in list")
    role.permissions = list(perms)
    audit(db, actor, "role.permissions", "role", role.id, {"permissions": sorted(body.permissions)})
    return {"id": role.id, "name": role.name, "permissions": sorted(body.permissions)}


# ---- departments ---------------------------------------------------------------------------------
@router.get("/departments")
def list_departments(include_inactive: bool = True, db: Session = Depends(get_db, scope="function"), _=Depends(current_user)):
    return [{"id": d.id, "name": d.name, "is_active": d.is_active} for d in db.scalars(select(Department).order_by(Department.name))
            if d.is_active or include_inactive]


@router.post("/departments", status_code=201)
def create_department(body: dict, db: Session = Depends(get_db, scope="function"), actor: User = Depends(require("employees.write"))):
    name = (body.get("name") or "").strip()
    if not name:
        raise HTTPException(422, "name required")
    if db.scalar(select(Department).where(Department.name == name)):
        raise HTTPException(409, "Department already exists")
    d = Department(name=name)
    db.add(d)
    db.flush()
    audit(db, actor, "department.create", "department", d.id)
    return {"id": d.id, "name": d.name, "is_active": True}


@router.patch("/departments/{did}")
def update_department(did: int, body: dict, db: Session = Depends(get_db, scope="function"), actor: User = Depends(require("employees.write"))):
    """Rename or (de)activate a department (owner and admin). Employees keep their department when it is deactivated."""
    d = db.get(Department, did)
    if not d:
        raise HTTPException(404, "Department not found")
    if "name" in body:
        name = (body.get("name") or "").strip()
        if not name:
            raise HTTPException(422, "name required")
        if db.scalar(select(Department).where(func.lower(Department.name) == name.lower(), Department.id != did)):
            raise HTTPException(409, "Another department has that name")
        d.name = name
    if "is_active" in body:
        if not isinstance(body["is_active"], bool):
            raise HTTPException(422, "is_active must be true or false")
        d.is_active = body["is_active"]
    audit(db, actor, "department.update", "department", d.id, {k: body[k] for k in ("name", "is_active") if k in body})
    return {"id": d.id, "name": d.name, "is_active": d.is_active}


@router.delete("/departments/{did}")
def delete_department_api(did: int, db: Session = Depends(get_db, scope="function"), actor: User = Depends(require("employees.write"))):
    """Remove a department (owner and admin). Its employees and machines are kept, just detached from it."""
    from app.services.removal import delete_department
    d = db.get(Department, did)
    if not d:
        raise HTTPException(404, "Department not found")
    return delete_department(db, d, actor)


@router.delete("/users/{uid}", status_code=204)
def delete_user(uid: int, db: Session = Depends(get_db, scope="function"), actor: User = Depends(require("users.delete"))):
    """Permanent removal is only possible for an account that never did anything (e.g. created by mistake).
    Anyone with history is deactivated instead, so production/inventory/audit records always keep their author."""
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "User not found")
    if u.id == actor.id:
        raise HTTPException(409, "You cannot delete your own account")
    _guard_rank(actor, u.role.rank)
    refs = {
        "production records": db.scalar(select(func.count()).select_from(ProductionLog).where(ProductionLog.user_id == uid)),
        "inventory records": db.scalar(select(func.count()).select_from(InventoryTransaction).where(InventoryTransaction.user_id == uid)),
        "workflow history": db.scalar(select(func.count()).select_from(WorkflowHistory).where(WorkflowHistory.user_id == uid)),
        "assigned tasks": db.scalar(select(func.count()).select_from(ComponentProcess).where(
            (ComponentProcess.assigned_user_id == uid) | (ComponentProcess.dependency_override_by == uid))),
        "bonus XP records": db.scalar(select(func.count()).select_from(XpAward).where((XpAward.user_id == uid) | (XpAward.awarded_by == uid))),
        "audit entries": db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.user_id == uid)),
        "uploaded files": db.scalar(select(func.count()).select_from(Attachment).where(Attachment.uploaded_by == uid)),
        "machine records": (db.scalar(select(func.count()).select_from(MachineMaintenance).where(MachineMaintenance.performed_by == uid)) or 0)
                           + (db.scalar(select(func.count()).select_from(MachineDowntime).where(MachineDowntime.reported_by == uid)) or 0),
    }
    used = {k: v for k, v in refs.items() if v}
    if used:
        raise HTTPException(409, "This account has history (" + ", ".join(f"{v} {k}" for k, v in used.items()) +
                            "). Deactivate it instead - records must keep their author.")
    audit(db, actor, "user.delete", "user", uid, {"username": u.username})
    if u.employee:
        db.delete(u.employee)   # remove the profile explicitly (the ORM would otherwise try to null its user_id)
        db.flush()
    db.delete(u)


@router.post("/users/{uid}/award-xp")
def award_xp(uid: int, body: AwardIn, db: Session = Depends(get_db, scope="function"), actor: User = Depends(require("employees.award"))):
    """Extra credits for an employee who is working better. Recorded in an append-only table."""
    u = db.get(User, uid)
    if not u or not u.is_active:
        raise HTTPException(404, "Active user not found")
    if u.role.name == "owner":
        raise HTTPException(409, "The owner does not earn XP")
    if not u.employee:
        raise HTTPException(409, "This account has no employee profile")
    db.add(XpAward(user_id=u.id, amount=body.xp, reason=body.reason, awarded_by=actor.id))
    from app.services.xp_ledger import post_external
    post_external(db, u.id, "bonus", body.xp, body.reason, actor=actor)
    audit(db, actor, "xp.award", "user", u.id, {"xp": body.xp, "reason": body.reason})
    notify_users(db, [u.id], "bonus_xp", f"+{body.xp} bonus XP", f"{actor.full_name}: {body.reason}", {"xp": body.xp})
    emit(db, "profile.changed", {"user_id": u.id}, users=[u.id])
    return user_out(u)


@router.get("/users/{uid}/xp-awards")
def xp_awards(uid: int, db: Session = Depends(get_db, scope="function"), _=Depends(require("employees.read"))):
    rows = db.scalars(select(XpAward).where(XpAward.user_id == uid).order_by(XpAward.id.desc()).limit(200))
    return [{"id": r.id, "xp": r.amount, "reason": r.reason, "awarded_by": r.awarded_by, "at": r.created_at} for r in rows]


@router.get("/users/{uid}/profile")
def worker_profile(uid: int, db: Session = Depends(get_db, scope="function"), actor: User = Depends(current_user)):
    """Everything about one employee on one page: identity, XP/level/streak, output by period, quality, daily trend,
    stage breakdown, current tasks, recent activity, bonus credits, devices, rank. Visible to the person themself and
    to anyone with employees.read."""
    from datetime import timedelta
    from app.api.deps import has
    from app.api.production import task_out
    from app.models import Achievement, Component, Order, Process, Suborder, UserAchievement
    from app.services.xp import xp_to_next_level
    if uid != actor.id and not has(actor, "employees.read"):
        raise HTTPException(403, "Missing permission: employees.read")
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "User not found")
    e = u.employee
    now = datetime.now(timezone.utc)
    sod = now.replace(hour=0, minute=0, second=0, microsecond=0)
    periods = {"today": sod, "week": sod - timedelta(days=6), "month": sod - timedelta(days=29), "all": datetime(2000, 1, 1, tzinfo=timezone.utc)}
    stats = {}
    for name, since in periods.items():
        done, rej, xp, n = db.execute(select(func.coalesce(func.sum(ProductionLog.completed_delta), 0), func.coalesce(func.sum(ProductionLog.rejected_delta), 0),
                                             func.coalesce(func.sum(ProductionLog.xp_awarded), 0), func.count())
                                      .where(ProductionLog.user_id == uid, ProductionLog.created_at >= since)).one()
        stats[name] = {"pieces": int(done), "rejected": int(rej), "xp": int(xp), "updates": int(n),
                       "quality_pct": round(100 * done / (done + rej), 1) if done + rej else None}
    days = db.execute(select(func.date(ProductionLog.created_at), func.sum(ProductionLog.completed_delta), func.sum(ProductionLog.xp_awarded))
                      .where(ProductionLog.user_id == uid, ProductionLog.created_at >= sod - timedelta(days=13))
                      .group_by(func.date(ProductionLog.created_at))).all()
    by_day = {str(d): (int(p or 0), int(x or 0)) for d, p, x in days}
    daily = [{"date": str((sod - timedelta(days=i)).date()), "pieces": by_day.get(str((sod - timedelta(days=i)).date()), (0, 0))[0],
              "xp": by_day.get(str((sod - timedelta(days=i)).date()), (0, 0))[1]} for i in range(13, -1, -1)]
    active_days = db.scalar(select(func.count(func.distinct(func.date(ProductionLog.created_at)))).where(ProductionLog.user_id == uid)) or 0
    stages = db.execute(select(Process.name, func.coalesce(func.sum(ProductionLog.completed_delta), 0), func.coalesce(func.sum(ProductionLog.rejected_delta), 0))
                        .select_from(ProductionLog).join(ComponentProcess, ProductionLog.component_process_id == ComponentProcess.id)
                        .join(Process, ComponentProcess.process_id == Process.id).where(ProductionLog.user_id == uid)
                        .group_by(Process.name).order_by(func.sum(ProductionLog.completed_delta).desc())).all()
    status_counts = dict(db.execute(select(ComponentProcess.status, func.count()).where(ComponentProcess.assigned_user_id == uid)
                                    .group_by(ComponentProcess.status)).all())
    open_steps = db.scalars(select(ComponentProcess).where(ComponentProcess.assigned_user_id == uid, ComponentProcess.status != "completed",
                                                           ComponentProcess.is_enabled.is_(True)).limit(25)).unique().all()
    recent = db.execute(select(ProductionLog, Process.name, Component.name, Order.order_number)
                        .join(ComponentProcess, ProductionLog.component_process_id == ComponentProcess.id)
                        .join(Process, ComponentProcess.process_id == Process.id).join(Component, ComponentProcess.component_id == Component.id)
                        .join(Suborder, Component.suborder_id == Suborder.id).join(Order, Suborder.order_id == Order.id)
                        .where(ProductionLog.user_id == uid).order_by(ProductionLog.id.desc()).limit(15)).all()
    names = {x.id: x.full_name for x in db.scalars(select(User)).unique()}
    awards = db.scalars(select(XpAward).where(XpAward.user_id == uid).order_by(XpAward.id.desc()).limit(20)).all()
    sessions = db.scalars(select(UserSession).where(UserSession.user_id == uid).order_by(UserSession.id.desc()).limit(5)).all()
    ach = db.execute(select(Achievement.title, Achievement.description, UserAchievement.earned_at)
                     .join(UserAchievement, UserAchievement.achievement_id == Achievement.id).where(UserAchievement.user_id == uid)).all()
    xp_on = u.role.name != "owner"          # the owner has no XP, level, rank or streak
    xp = (e.xp if e else 0) if xp_on else 0
    rank = 1 + (db.scalar(select(func.count()).select_from(Employee).join(User, User.id == Employee.user_id)
                          .join(Role, Role.id == User.role_id)
                          .where(User.is_active.is_(True), Role.name != "owner", Employee.xp > xp)) or 0)
    team = db.scalar(select(func.count()).select_from(Employee).join(User, User.id == Employee.user_id)
                     .join(Role, Role.id == User.role_id).where(User.is_active.is_(True), Role.name != "owner"))
    last_active = db.scalar(select(func.max(ProductionLog.created_at)).where(ProductionLog.user_id == uid))
    return {
        "user": user_out_full(u),
        "created_at": u.created_at, "must_change_password": u.must_change_password,
        "gamification": {"xp_enabled": xp_on, "xp": xp, "level": (e.level if e else 1) if xp_on else 1, "xp_to_next_level": xp_to_next_level(xp) if xp_on else 0,
                         "streak_days": (e.streak_days if e else 0) if xp_on else 0,
                         "rank": rank if xp_on else None, "team_size": team, "achievements": [{"title": t, "description": d, "earned_at": at} for t, d, at in ach]},
        "stats": stats, "active_days": int(active_days),
        "avg_pieces_per_active_day": round(stats["all"]["pieces"] / active_days, 1) if active_days else 0,
        "daily": daily,
        "stages": [{"stage": n, "pieces": int(c), "rejected": int(r)} for n, c, r in stages],
        "tasks": {"by_status": status_counts, "open": [task_out(s) for s in open_steps]},
        "recent_activity": [{"at": l.created_at, "stage": st, "component": cn, "order": on, "completed": l.completed_delta,
                             "rejected": l.rejected_delta, "xp": l.xp_awarded, "note": l.note} for l, st, cn, on in recent],
        "bonus_awards": [{"xp": a.amount, "reason": a.reason, "by": names.get(a.awarded_by), "at": a.created_at} for a in awards],
        "last_active": last_active,
        "last_login": sessions[0].created_at if sessions else None,
        "devices": [{"device": s.device_name or "(unnamed)", "signed_in": s.created_at, "active": s.revoked_at is None} for s in sessions],
    }


def user_out_full(u: User) -> dict:
    from app.api.auth import user_out
    o = user_out(u)
    o["phone"] = u.employee.phone if u.employee else ""
    return o
