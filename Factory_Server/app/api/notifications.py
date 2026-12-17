from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from app.api.deps import current_user, perms_of, require, user_from_token
from app.core.db import SessionLocal, get_db
from app.models import Department, Employee, Notification, Role, User
from app.services.audit import audit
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


def n_out(n: Notification) -> dict:
    return {"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "payload": n.payload,
            "is_read": n.is_read, "created_at": n.created_at}


@router.get("/notifications")
def list_notifications(unread_only: bool = False, limit: int = 100, db: Session = Depends(get_db, scope="function"),
                       user: User = Depends(current_user)):
    q = select(Notification).where(Notification.user_id == user.id).order_by(Notification.id.desc()).limit(min(limit, 500))
    if unread_only:
        q = q.where(Notification.is_read.is_(False))
    return [n_out(n) for n in db.scalars(q)]


@router.post("/notifications/{nid}/read", status_code=204)
def mark_read(nid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    n = db.get(Notification, nid)
    if not n or n.user_id != user.id:
        raise HTTPException(404, "Notification not found")
    n.is_read = True


@router.post("/notifications/read-all", status_code=204)
def read_all(db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    db.execute(update(Notification).where(Notification.user_id == user.id, Notification.is_read.is_(False))
               .values(is_read=True))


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
    notify_users(db, ids, body.kind, body.title, body.body, {"from_user_id": actor.id, "from": actor.full_name})
    audit(db, actor, "message.send", "notification", "", {"recipients": len(ids), "title": body.title})
    return {"recipients": len(ids)}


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
