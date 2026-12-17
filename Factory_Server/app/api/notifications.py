import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field
from sqlalchemy import Integer, cast, delete, func, select, update
from sqlalchemy.orm import Session
from app.api.deps import current_user, perms_of, require, user_from_token
from app.core.db import SessionLocal, get_db
from app.models import Department, Employee, Notification, Role, User
from app.services.audit import audit
from app.services.events import emit
from app.services.notify import notify_users
from app.ws.hub import hub

router = APIRouter(tags=["notifications"])


class MessageIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str = ""
    user_ids: list[int] = []
    role: str | None = None
    department_id: int | None = None
    kind: str = Field(default="message", pattern="^(message|update_request)$")  # update_request = owner asks for a status update


class MessageEdit(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    body: str | None = None


class ClearIn(BaseModel):
    read_only: bool = True      # True: delete only notifications already read; False: delete all of my notifications


def n_out(n: Notification) -> dict:
    return {"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "payload": n.payload,
            "is_read": n.is_read, "created_at": n.created_at, "message_id": n.message_id,
            "edited": n.edited_at is not None, "edited_at": n.edited_at}


@router.get("/notifications")
def list_notifications(unread_only: bool = False, limit: int = 100, kind: str = "", q: str = "", read: bool | None = None,
                       db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    """My notifications. v4.1 filters: kind, read (true/false), q (title/body contains, case-insensitive)."""
    stmt = select(Notification).where(Notification.user_id == user.id).order_by(Notification.id.desc()).limit(min(limit, 500))
    if unread_only or read is False:
        stmt = stmt.where(Notification.is_read.is_(False))
    elif read is True:
        stmt = stmt.where(Notification.is_read.is_(True))
    if kind:
        stmt = stmt.where(Notification.kind == kind)
    for w in q.split():
        pat = "%" + w.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        stmt = stmt.where(Notification.title.ilike(pat, escape="\\") | Notification.body.ilike(pat, escape="\\"))
    return [n_out(n) for n in db.scalars(stmt)]


@router.post("/notifications/{nid}/read", status_code=204)
def mark_read(nid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    n = db.get(Notification, nid)
    if not n or n.user_id != user.id:
        raise HTTPException(404, "Notification not found")
    n.is_read = True


@router.post("/notifications/{nid}/unread", status_code=204)
def mark_unread(nid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    n = db.get(Notification, nid)
    if not n or n.user_id != user.id:
        raise HTTPException(404, "Notification not found")
    n.is_read = False


class BulkIn(BaseModel):
    action: str = Field(pattern="^(read|unread|delete)$")
    ids: list[int] = Field(min_length=1, max_length=500)


@router.post("/notifications/bulk")
def bulk_notifications(body: BulkIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    """v4.1: act on several of MY notifications at once. Only my own copies are touched; deleting a notification never touches the
    order / task / message it was about. Ids that are not mine are ignored (and counted), never an error that reveals them."""
    mine = list(db.scalars(select(Notification.id).where(Notification.user_id == user.id, Notification.id.in_(set(body.ids)))))
    if mine:
        if body.action == "delete":
            db.execute(delete(Notification).where(Notification.user_id == user.id, Notification.id.in_(mine)).execution_options(synchronize_session=False))
        else:
            db.execute(update(Notification).where(Notification.user_id == user.id, Notification.id.in_(mine))
                       .values(is_read=body.action == "read").execution_options(synchronize_session=False))
    return {"action": body.action, "changed": len(mine), "ignored": len(set(body.ids)) - len(mine)}


@router.post("/notifications/read-all")
def read_all(db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    """Mark every notification of the caller as read. Answers 200 {"updated": n} (it used to answer an empty 204, which some
    clients treat as an error when the request carries a JSON body)."""
    res = db.execute(update(Notification).where(Notification.user_id == user.id, Notification.is_read.is_(False))
                     .values(is_read=True).execution_options(synchronize_session=False))
    return {"updated": res.rowcount or 0}


@router.post("/notifications/clear")
def clear_notifications(body: ClearIn | None = None, db: Session = Depends(get_db, scope="function"),
                        user: User = Depends(current_user)):
    """Delete my own notifications (read ones by default, or all of them). Other people's copies are untouched."""
    q = delete(Notification).where(Notification.user_id == user.id)
    if body is None or body.read_only:
        q = q.where(Notification.is_read.is_(True))
    res = db.execute(q.execution_options(synchronize_session=False))
    return {"deleted": res.rowcount or 0}


@router.delete("/notifications/{nid}", status_code=204)
def delete_notification(nid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    """Delete one of MY notifications (only my copy)."""
    n = db.get(Notification, nid)
    if not n or n.user_id != user.id:
        raise HTTPException(404, "Notification not found")
    db.delete(n)


# ---- messages I sent: edit / unsend for everybody ------------------------------------------------------------------
def _sent_group(db: Session, user: User, message_id: str) -> list[Notification]:
    rows = list(db.scalars(select(Notification).where(Notification.message_id == message_id)))
    if not rows:
        raise HTTPException(404, "Message not found (it may already have been unsent)")
    if rows[0].sender_id != user.id and user.role.name != "owner":
        raise HTTPException(403, "Only the sender (or the owner) can change or unsend this message")
    return rows


@router.get("/notifications/sent")
def sent_messages(limit: int = 100, db: Session = Depends(get_db, scope="function"),
                  user: User = Depends(require("notifications.send"))):
    """Messages I sent, newest first, with how many people received / read each one."""
    q = (select(Notification.message_id, func.min(Notification.title), func.min(Notification.body), func.min(Notification.kind),
                func.count(), func.sum(cast(Notification.is_read, Integer)), func.max(Notification.created_at),
                func.max(Notification.edited_at))
         .where(Notification.sender_id == user.id, Notification.message_id.is_not(None))
         .group_by(Notification.message_id).order_by(func.max(Notification.created_at).desc()).limit(min(limit, 300)))
    return [{"message_id": mid, "title": t, "body": b, "kind": k, "recipients": int(c), "read_by": int(r or 0),
             "created_at": ca, "edited_at": ea} for mid, t, b, k, c, r, ca, ea in db.execute(q)]


@router.patch("/notifications/sent/{message_id}")
def edit_message(message_id: str, body: MessageEdit, db: Session = Depends(get_db, scope="function"),
                 user: User = Depends(require("notifications.send"))):
    """Edit the title / text of a message I sent; every recipient's copy changes and is marked 'edited'."""
    rows = _sent_group(db, user, message_id)
    d = body.model_dump(exclude_unset=True)
    if not d:
        raise HTTPException(422, "Nothing to change")
    now = datetime.now(timezone.utc)
    for n in rows:
        if "title" in d and d["title"] is not None:
            n.title = d["title"].strip()
        if "body" in d and d["body"] is not None:
            n.body = d["body"]
        n.edited_at = now
    audit(db, user, "message.edit", "notification", message_id, {"recipients": len(rows)})
    emit(db, "notification.updated", {"message_id": message_id}, users=[n.user_id for n in rows])
    return {"message_id": message_id, "recipients": len(rows), "edited_at": now}


@router.delete("/notifications/sent/{message_id}", status_code=204)
def unsend_message(message_id: str, db: Session = Depends(get_db, scope="function"),
                   user: User = Depends(require("notifications.send"))):
    """Unsend: remove the message from every recipient's inbox."""
    rows = _sent_group(db, user, message_id)
    ids = [n.user_id for n in rows]
    db.execute(delete(Notification).where(Notification.message_id == message_id).execution_options(synchronize_session=False))
    audit(db, user, "message.unsend", "notification", message_id, {"recipients": len(ids)})
    emit(db, "notification.deleted", {"message_id": message_id}, users=ids)


@router.post("/notifications/send")
def send_message(body: MessageIn, db: Session = Depends(get_db, scope="function"), actor: User = Depends(require("notifications.send"))):
    ids = set(body.user_ids)
    if body.role:
        role = db.scalar(select(Role).where(Role.name == body.role))
        if not role:
            raise HTTPException(422, "Unknown role")
        ids |= set(db.scalars(select(User.id).where(User.role_id == role.id, User.is_active.is_(True))))
    if body.department_id:
        if not db.get(Department, body.department_id):
            raise HTTPException(422, "Unknown department")
        ids |= set(db.scalars(select(Employee.user_id).join(User, User.id == Employee.user_id)
                              .where(Employee.department_id == body.department_id, User.is_active.is_(True))))
    if not ids:
        raise HTTPException(422, "No recipients selected")
    mid = str(uuid.uuid4())
    notify_users(db, ids, body.kind, body.title, body.body, {"from_user_id": actor.id, "from": actor.full_name},
                 message_id=mid, sender_id=actor.id)
    audit(db, actor, "message.send", "notification", mid, {"recipients": len(ids), "title": body.title})
    return {"recipients": len(ids), "message_id": mid}


@router.websocket("/ws")
async def ws_endpoint(ws: WebSocket, token: str = ""):
    """Realtime channel. Connect with ws://host/ws?token=<access token>.
    Server -> client messages: {"event": "<name>", "payload": {...}}. Clients may send "ping" (replied "pong").
    After any reconnect the phone should call GET /sync/notifications?since_id=... and refetch open screens."""
    import anyio
    with SessionLocal() as db:
        user = await anyio.to_thread.run_sync(user_from_token, token, db) if token else None
        perms = perms_of(user) if user else set()
        uid = user.id if user else None
    if uid is None:
        await ws.close(code=4401)
        return
    conn = await hub.connect(ws, uid, perms)
    try:
        while True:
            msg = await ws.receive_text()
            if msg == "ping":
                await ws.send_text("pong")
    except WebSocketDisconnect:
        pass
    finally:
        hub.disconnect(conn)
