"""In-process WebSocket hub. One factory PC = one process, so no external broker is needed."""
import json
import logging
from dataclasses import dataclass, field
from fastapi import WebSocket

log = logging.getLogger("tantra.ws")


@dataclass
class Conn:
    ws: WebSocket
    user_id: int
    perms: set[str] = field(default_factory=set)


class Hub:
    def __init__(self):
        self.conns: list[Conn] = []

    async def connect(self, ws: WebSocket, user_id: int, perms: set[str]) -> Conn:
        await ws.accept()
        c = Conn(ws, user_id, perms)
        self.conns.append(c)
        return c

    def disconnect(self, c: Conn):
        if c in self.conns:
            self.conns.remove(c)

    async def dispatch(self, events: list[dict]):
        """event = {event, payload, users: [ids] | None, permission: str | None}. None/None = everyone."""
        for ev in events:
            msg = json.dumps({"event": ev["event"], "payload": ev["payload"]}, default=str)
            for c in list(self.conns):
                if ev.get("users") is not None and c.user_id not in ev["users"]:
                    continue
                if ev.get("permission") and ev["permission"] not in c.perms:
                    continue
                try:
                    await c.ws.send_text(msg)
                except Exception:  # dead socket; drop it
                    log.info("dropping dead websocket for user %s", c.user_id)
                    self.disconnect(c)


hub = Hub()
