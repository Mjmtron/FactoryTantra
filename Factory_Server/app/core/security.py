"""Password hashing and JWT helpers. Plain-text passwords are never stored."""
from datetime import datetime, timedelta, timezone
import jwt
from jwt import PyJWTError as JWTError
from passlib.context import CryptContext
from app.core.config import get_settings

_pwd = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=get_settings().bcrypt_rounds)
ALGO = "HS256"


def hash_password(p: str) -> str:
    return _pwd.hash(p)


def verify_password(p: str, hashed: str) -> bool:
    return _pwd.verify(p, hashed)


def _make(sub: str, kind: str, delta: timedelta, extra: dict | None = None) -> str:
    s = get_settings()
    payload = {"sub": sub, "typ": kind, "exp": datetime.now(timezone.utc) + delta, **(extra or {})}
    return jwt.encode(payload, s.secret_key, algorithm=ALGO)


def make_access_token(user_id: int, session_id: int) -> str:
    return _make(str(user_id), "access", timedelta(minutes=get_settings().access_token_minutes), {"sid": session_id})


def make_refresh_token(user_id: int, session_id: int) -> str:
    return _make(str(user_id), "refresh", timedelta(days=get_settings().refresh_token_days), {"sid": session_id})


def decode_token(token: str, kind: str) -> dict | None:
    try:
        # algorithms is pinned (never taken from the token header); exp and a present "sub" are required
        data = jwt.decode(token, get_settings().secret_key, algorithms=[ALGO], options={"require": ["exp", "sub"]})
    except JWTError:
        return None
    return data if data.get("typ") == kind else None
