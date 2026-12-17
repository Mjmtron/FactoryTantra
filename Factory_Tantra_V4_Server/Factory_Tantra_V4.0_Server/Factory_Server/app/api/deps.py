"""Auth dependencies: current user from bearer token, session-revocation check, permission guards."""
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from app.core.db import get_db
from app.core.security import decode_token
from app.models import User, UserSession

bearer = HTTPBearer(auto_error=False)


def user_from_token(token: str, db: Session) -> User | None:
    data = decode_token(token, "access")
    if not data:
        return None
    sess = db.get(UserSession, data.get("sid"))
    user = db.get(User, int(data["sub"]))
    if not sess or sess.revoked_at is not None or sess.user_id != (user.id if user else -1):
        return None
    return user if user and user.is_active else None


def current_user(cred: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db, scope="function")) -> User:
    user = user_from_token(cred.credentials, db) if cred else None
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired credentials",
                            headers={"WWW-Authenticate": "Bearer"})
    return user


def perms_of(user: User) -> set[str]:
    return {p.code for p in user.role.permissions}


def require(*codes: str):
    """Dependency factory: user must hold ALL listed permission codes."""
    def dep(user: User = Depends(current_user)) -> User:
        missing = [c for c in codes if c not in perms_of(user)]
        if missing:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Missing permission: {', '.join(missing)}")
        return user
    return dep


def has(user: User, code: str) -> bool:
    return code in perms_of(user)
