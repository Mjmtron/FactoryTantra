"""Read-your-writes over a REAL network connection (uvicorn in a thread, plain HTTP client).

The in-process TestClient cannot show this class of bug: if the database COMMIT happens after the HTTP response has been
sent, a fast client can read stale data right after a successful write, and a failed commit would still have been reported
as success. This test hammers write-then-read sequences to make sure the commit always happens BEFORE the response."""
import socket
import threading
import time
import httpx
import pytest
import uvicorn
from tests.conftest import make_user
from app.main import app


@pytest.fixture()
def live_server(client, db):  # `client` fixture first: it runs app startup (seeds roles) and truncates tables
    make_user(db, "boss", "owner")
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", lifespan="off"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    t.join(timeout=5)


def test_write_is_visible_to_the_very_next_request(live_server):
    c = httpx.Client(base_url=live_server, timeout=10)
    tok = c.post("/auth/login", json={"username": "boss", "password": "Passw0rd!x"}).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    cat = next(x for x in c.get("/inventory-categories", headers=h).json() if x["name"] == "Gas")
    item = c.post("/inventory", headers=h, json={"category_id": cat["id"], "name": "O2", "unit": "cyl"}).json()
    stale = []
    for i in range(1, 121):
        r = c.post(f"/inventory/{item['id']}/transactions", headers=h, json={"kind": "add", "quantity": 1})
        assert r.status_code == 201
        qty = float(c.get(f"/inventory/{item['id']}", headers=h).json()["quantity"])
        if qty != i:
            stale.append((i, qty))
    assert not stale, f"{len(stale)} of 120 reads saw stale data right after a successful write, e.g. {stale[:3]}"


def test_failed_commit_is_never_reported_as_success(live_server, monkeypatch):
    """If the commit raises, the client must get an error status, not a 2xx that was already sent."""
    from sqlalchemy.orm import Session
    c = httpx.Client(base_url=live_server, timeout=10)
    tok = c.post("/auth/login", json={"username": "boss", "password": "Passw0rd!x"}).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    real_commit = Session.commit
    state = {"armed": False}

    def flaky_commit(self):
        if state["armed"]:
            state["armed"] = False
            raise RuntimeError("simulated commit failure")
        return real_commit(self)

    monkeypatch.setattr(Session, "commit", flaky_commit)
    state["armed"] = True
    r = c.post("/companies", headers=h, json={"name": "Ghost Co"})
    assert r.status_code >= 500, f"client was told {r.status_code} although the commit failed"
    with httpx.Client(base_url=live_server, timeout=10) as fresh:   # the server closes the connection after an unhandled error
        assert all(x["name"] != "Ghost Co" for x in fresh.get("/companies", headers=h).json())   # nothing was saved
