"""Internal notifications: persisted (so missed ones sync on reconnect) + pushed over WebSocket."""
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import Notification, Role, User
from app.services.events import emit


def notify_users(db: Session, user_ids, kind: str, title: str, body: str = "", payload: dict | None = None,
                 message_id: str | None = None, sender_id: int | None = None):
    """message_id + sender_id are set for human messages only, so the sender can later edit / unsend every copy."""
    ids = sorted({i for i in user_ids if i})
    if not ids:
        return
    for uid in ids:
        db.add(Notification(user_id=uid, kind=kind, title=title, body=body, payload=payload or {},
                            message_id=message_id, sender_id=sender_id))
    emit(db, "notification", {"kind": kind, "title": title, "body": body, **(payload or {})}, users=ids)


def users_with_permission(db: Session, code: str) -> list[int]:
    users = db.scalars(select(User).where(User.is_active.is_(True))).unique().all()
    return [u.id for u in users if any(p.code == code for p in u.role.permissions)]


def notify_permission(db: Session, code: str, kind: str, title: str, body: str = "", payload: dict | None = None):
    notify_users(db, users_with_permission(db, code), kind, title, body, payload)
