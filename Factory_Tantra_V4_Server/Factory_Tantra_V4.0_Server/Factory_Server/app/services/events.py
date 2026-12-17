"""Collect realtime events during a request; they are dispatched ONLY after the DB commit succeeds
(see core.db.get_db) so clients never hear about changes that were rolled back."""
from sqlalchemy.orm import Session


def emit(db: Session, event: str, payload: dict | None = None, users: list[int] | None = None,
         permission: str | None = None) -> None:
    db.info.setdefault("events", []).append(
        {"event": event, "payload": payload or {}, "users": users, "permission": permission})
