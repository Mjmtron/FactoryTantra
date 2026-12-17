from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from slowapi import Limiter
from slowapi.util import get_remote_address
from app.api.deps import current_user, perms_of
from app.core.config import get_settings
from app.core.db import get_db
from app.core.security import (decode_token, hash_password, make_access_token, make_refresh_token, verify_password)
from app.models import User, UserSession
from app.schemas.auth import ChangePasswordIn, LoginIn, RefreshIn, SelfUpdate, TokenOut
from app.services.audit import audit
from app.core.permissions import NON_FLOOR_ROLES

router = APIRouter(prefix="/auth", tags=["auth"])
limiter = Limiter(key_func=get_remote_address, default_limits=[get_settings().rate_limit_default])
MAX_FAILS, LOCK_MINUTES = 5, 15


def user_out(u: User) -> dict:
    e = u.employee
    return {"id": u.id, "username": u.username, "full_name": u.full_name, "role": u.role.name,
            "is_active": u.is_active, "archived": u.archived_at is not None, "deactivated_at": u.deactivated_at,
            "archived_at": u.archived_at, "department_id": e.department_id if e else None,
            "department": e.department.name if e and e.department else None,
            "job_title_id": e.job_title_id if e else None,
            "job_title": e.job_title.name if e and e.job_title else None,
            "workstation": e.workstation if e else "", "availability": e.availability if e else "available", "xp": (e.xp if e else 0) if not u.is_non_floor else 0, "level": (e.level if e else 1) if not u.is_non_floor else 1,
            "xp_enabled": not u.is_non_floor, "works_on_floor": bool(e.works_on_floor) if e else False, "participates_in_production": not u.is_non_floor,
            "permissions": sorted(perms_of(u))}


def _log_failure(db, user, username: str, ip: str, reason: str, commit: bool = True):
    """Failed sign-ins are audited (username as typed, address, reason - never the password) for login-failure monitoring."""
    audit(db, user, "login_failed", "user", user.id if user else "", {"username": username[:80], "ip": ip, "reason": reason})
    if commit:
        db.commit()


@router.post("/login", response_model=TokenOut)
@limiter.limit(get_settings().rate_limit_login)
def login(request: Request, body: LoginIn, db: Session = Depends(get_db, scope="function")):
    user = db.scalar(select(User).where(User.username == body.username))
    now = datetime.now(timezone.utc)
    # Same generic error for unknown user / bad password / deactivated, so accounts cannot be enumerated.
    bad = HTTPException(401, "Invalid username or password")
    ip = get_remote_address(request)
    if not user:
        _log_failure(db, None, body.username, ip, "unknown user")
        raise bad
    if user.locked_until and user.locked_until > now:
        _log_failure(db, user, body.username, ip, "locked")
        raise HTTPException(423, "Account temporarily locked after repeated failures. Try again later.")
    if not verify_password(body.password, user.password_hash):
        user.failed_logins += 1
        locked = user.failed_logins >= MAX_FAILS
        if locked:
            user.locked_until = now + timedelta(minutes=LOCK_MINUTES)
            user.failed_logins = 0
        _log_failure(db, user, body.username, ip, "account locked" if locked else "bad password", commit=False)
        db.commit()  # persist the counter even though we are about to raise
        raise bad
    if not user.is_active:
        _log_failure(db, user, body.username, ip, "deactivated")
        raise bad
    user.failed_logins, user.locked_until = 0, None
    sess = UserSession(user_id=user.id, device_name=body.device_name)
    db.add(sess)
    db.flush()
    audit(db, user, "login", "user", user.id, {"device": body.device_name})
    return TokenOut(access_token=make_access_token(user.id, sess.id), refresh_token=make_refresh_token(user.id, sess.id),
                    must_change_password=user.must_change_password)


@router.post("/refresh", response_model=TokenOut)
def refresh(body: RefreshIn, db: Session = Depends(get_db, scope="function")):
    data = decode_token(body.refresh_token, "refresh")
    if not data:
        raise HTTPException(401, "Invalid refresh token")
    sess, user = db.get(UserSession, data["sid"]), db.get(User, int(data["sub"]))
    if not sess or sess.revoked_at or not user or not user.is_active:
        raise HTTPException(401, "Session revoked")
    return TokenOut(access_token=make_access_token(user.id, sess.id), refresh_token=make_refresh_token(user.id, sess.id),
                    must_change_password=user.must_change_password)


@router.post("/logout", status_code=204)
def logout(cred=Depends(current_user), db: Session = Depends(get_db, scope="function")):
    now = datetime.now(timezone.utc)
    for s in db.scalars(select(UserSession).where(UserSession.user_id == cred.id, UserSession.revoked_at.is_(None))):
        s.revoked_at = now  # simple policy: logout ends all of this user's sessions
    return None


@router.get("/me")
def me(user: User = Depends(current_user)):
    return user_out(user)


@router.post("/change-password", status_code=204)
def change_password(body: ChangePasswordIn, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    if not verify_password(body.old_password, user.password_hash):
        raise HTTPException(400, "Old password is incorrect")
    from app.api.users import _check_dev_password
    _check_dev_password(user.role.name, body.new_password)     # V4.0: developer passwords need 12+ characters with letters and digits
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    audit(db, user, "password.change", "user", user.id)


@router.patch("/me")
def update_me(body: SelfUpdate, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    """Anyone may edit their own name, username and phone. (Role changes need an administrator; the password has its own endpoint.)"""
    d = body.model_dump(exclude_unset=True)
    if d.get("username") and d["username"] != user.username:
        if db.scalar(select(User).where(User.username == d["username"], User.id != user.id)):
            raise HTTPException(409, "Username already exists")
        user.username = d["username"]
    if "full_name" in d:
        user.full_name = d["full_name"]
    if "phone" in d and user.employee:
        user.employee.phone = d["phone"] or ""
    audit(db, user, "profile.update", "user", user.id, d)
    return user_out(user)


# ---------------------------------------------------------------------------------------------- v3.0 browser (desktop owner) sessions
WEB_COOKIE = "tantra_rt"


def _web_headers_ok(request: Request):
    if request.headers.get("x-tantra-web") != "1":
        raise HTTPException(403, "Missing browser-session header")


def _set_cookie(request: Request, response: Response, token: str):
    secure = request.url.scheme == "https"
    response.set_cookie(WEB_COOKIE, token, max_age=get_settings().web_session_hours * 3600, httponly=True, secure=secure,
                        samesite="strict", path="/auth/web")


@router.post("/web/login")
@limiter.limit(get_settings().rate_limit_login)
def web_login(request: Request, response: Response, body: LoginIn, db: Session = Depends(get_db, scope="function")):
    """Browser sign-in for the desktop application (all roles; what each sees is decided by its permissions). The refresh token lives in an HttpOnly, SameSite=Strict cookie
    (Secure over https); the page only ever holds a short-lived access token in memory. Being on the private network
    (Tailscale) grants nothing: every request still needs this sign-in and a role permission."""
    s = get_settings()
    if s.web_require_https and request.url.scheme != "https" and request.client and request.client.host not in ("127.0.0.1", "::1"):
        raise HTTPException(403, "The browser console requires https on this server")
    tok = login(request, body, db)
    data = decode_token(tok.refresh_token, "refresh")
    user = db.get(User, int(data["sub"]))
    if not perms_of(user):      # V4.0: the desktop app serves every role (owner, admin, employee, developer); a role with no grants cannot sign in
        sess = db.get(UserSession, data["sid"])
        sess.revoked_at = datetime.now(timezone.utc)
        audit(db, user, "web_login_denied", "user", user.id, {"reason": "role has no permissions"})
        db.commit()
        raise HTTPException(403, "This account has no permissions, so it cannot use the browser application")
    sess = db.get(UserSession, data["sid"])
    sess.device_name = ("web:" + (body.device_name or "browser"))[:150]
    _set_cookie(request, response, tok.refresh_token)
    return {"access_token": tok.access_token, "token_type": "bearer", "expires_minutes": s.access_token_minutes,
            "must_change_password": tok.must_change_password, "user": user_out(user)}


@router.post("/web/refresh")
def web_refresh(request: Request, response: Response, db: Session = Depends(get_db, scope="function")):
    _web_headers_ok(request)
    raw = request.cookies.get(WEB_COOKIE)
    data = decode_token(raw, "refresh") if raw else None
    if not data:
        raise HTTPException(401, "Not signed in")
    sess, user = db.get(UserSession, data["sid"]), db.get(User, int(data["sub"]))
    if not sess or sess.revoked_at or not user or not user.is_active or not sess.device_name.startswith("web:"):
        raise HTTPException(401, "Session ended")
    if datetime.now(timezone.utc) - sess.created_at > timedelta(hours=get_settings().web_session_hours):
        sess.revoked_at = datetime.now(timezone.utc)
        db.commit()
        raise HTTPException(401, "Session expired - sign in again")
    return {"access_token": make_access_token(user.id, sess.id), "token_type": "bearer",
            "expires_minutes": get_settings().access_token_minutes, "user": user_out(user)}


@router.post("/web/logout", status_code=204)
def web_logout(request: Request, response: Response, db: Session = Depends(get_db, scope="function")):
    _web_headers_ok(request)
    raw = request.cookies.get(WEB_COOKIE)
    data = decode_token(raw, "refresh") if raw else None
    if data:
        sess = db.get(UserSession, data["sid"])
        if sess and not sess.revoked_at:
            sess.revoked_at = datetime.now(timezone.utc)
            audit(db, db.get(User, int(data["sub"])), "web_logout", "user", data["sub"])
    response.delete_cookie(WEB_COOKIE, path="/auth/web")
    return None
