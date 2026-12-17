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


def notify_grouped(db: Session, user_ids, kind: str, title: str, body: str = "", payload: dict | None = None, *,
                   group_key: str, event_key: str | None = None, bump: bool = True) -> int:
    """v3.1 consolidation. One notification per (user, group_key) that is UPDATED IN PLACE while it is still unread, so a
    stage that reports progress 20 times produces one entry, not 20. Returns how many users received a new or refreshed entry.
      * group_key - what the notification is about, e.g. "order:12:stage:3"
      * event_key - makes the call idempotent per user: the same event replayed (offline retry, double tap, a
                    rolled-forward handover) is ignored, never notified twice
      * an already READ notification is never rewritten silently: a fresh one is created so the change is seen again.
    Urgent things (rework, blocked tasks, inspection failures) must NOT use this: they stay individual rows."""
    from datetime import datetime, timezone
    ids = sorted({i for i in user_ids if i})
    if not ids:
        return 0
    now = datetime.now(timezone.utc)
    touched = []
    for uid in ids:
        if event_key and db.scalar(select(Notification.id).where(Notification.user_id == uid, Notification.event_key == event_key)):
            continue
        cur = db.scalar(select(Notification).where(Notification.user_id == uid, Notification.group_key == group_key,
                                                   Notification.is_read.is_(False)).order_by(Notification.id.desc()).limit(1))
        if cur is not None:
            cur.kind, cur.title, cur.body, cur.payload, cur.updated_at = kind, title, body, payload or {}, now
            cur.group_count = (cur.group_count or 1) + (1 if bump else 0)
            if event_key:
                cur.event_key = event_key
        else:
            db.add(Notification(user_id=uid, kind=kind, title=title, body=body, payload=payload or {}, group_key=group_key,
                                group_count=1, event_key=event_key))
        touched.append(uid)
    if touched:
        db.flush()
        emit(db, "notification", {"kind": kind, "title": title, "body": body, "group_key": group_key, **(payload or {})}, users=touched)
    return len(touched)
