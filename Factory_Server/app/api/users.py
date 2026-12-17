"""User/employee, role, permission and department administration."""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.auth import user_out
from app.api.deps import current_user, perms_of, require
from app.core.db import get_db
from app.core.security import hash_password
from app.models import Department, Employee, Permission, Role, User, UserSession
from app.schemas.auth import RoleCreate, RolePermsIn, UserCreate, UserUpdate
from app.services.audit import audit
from app.services.events import emit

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
def list_users(active: bool | None = None, db: Session = Depends(get_db), _=Depends(require("employees.read"))):
    q = select(User).order_by(User.full_name)
    if active is not None:
        q = q.where(User.is_active.is_(active))
    return [user_out(u) for u in db.scalars(q).unique()]


@router.post("/users", status_code=201)
def create_user(body: UserCreate, db: Session = Depends(get_db), actor: User = Depends(require("employees.write"))):
    role = _role(db, body.role)
    _guard_rank(actor, role.rank)
    if db.scalar(select(User).where(User.username == body.username)):
        raise HTTPException(409, "Username already exists")
    if body.department_id and not db.get(Department, body.department_id):
        raise HTTPException(422, "Department not found")
    u = User(username=body.username, password_hash=hash_password(body.password), full_name=body.full_name,
             role_id=role.id, must_change_password=True)
    u.employee = Employee(department_id=body.department_id, workstation=body.workstation, phone=body.phone)
    db.add(u)
    db.flush()
    audit(db, actor, "user.create", "user", u.id, {"role": role.name})
    return user_out(u)


@router.patch("/users/{uid}")
def update_user(uid: int, body: UserUpdate, db: Session = Depends(get_db),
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
    if "password" in d and d["password"]:
        u.password_hash = hash_password(d["password"])
        u.must_change_password = True
    e = u.employee or Employee(user_id=u.id)
    u.employee = e
    for f in ("department_id", "workstation", "phone"):
        if f in d:
            setattr(e, f, d[f])
    audit(db, actor, "user.update", "user", u.id, {k: v for k, v in d.items() if k != "password"})
    db.flush()
    db.refresh(u)
    return user_out(u)


@router.post("/users/{uid}/deactivate")
def deactivate(uid: int, db: Session = Depends(get_db), actor: User = Depends(require("users.deactivate"))):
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
    return user_out(u)


@router.post("/users/{uid}/reactivate")
def reactivate(uid: int, db: Session = Depends(get_db), actor: User = Depends(require("users.deactivate"))):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "User not found")
    _guard_rank(actor, u.role.rank)
    u.is_active = True
    audit(db, actor, "user.reactivate", "user", u.id)
    return user_out(u)


# ---- roles & permissions -----------------------------------------------------------------------
@router.get("/roles")
def list_roles(db: Session = Depends(get_db), _=Depends(require("employees.read"))):
    return [{"id": r.id, "name": r.name, "rank": r.rank, "is_system": r.is_system,
             "permissions": sorted(p.code for p in r.permissions)} for r in db.scalars(select(Role).order_by(Role.rank.desc()))]


@router.get("/permissions")
def list_permissions(db: Session = Depends(get_db), _=Depends(require("system.configure"))):
    return [{"code": p.code, "description": p.description} for p in db.scalars(select(Permission).order_by(Permission.code))]


@router.post("/roles", status_code=201)
def create_role(body: RoleCreate, db: Session = Depends(get_db), actor: User = Depends(require("system.configure"))):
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
def set_role_permissions(rid: int, body: RolePermsIn, db: Session = Depends(get_db),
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
def list_departments(db: Session = Depends(get_db), _=Depends(current_user)):
    return [{"id": d.id, "name": d.name, "is_active": d.is_active} for d in db.scalars(select(Department).order_by(Department.name))]


@router.post("/departments", status_code=201)
def create_department(body: dict, db: Session = Depends(get_db), actor: User = Depends(require("system.configure"))):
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
