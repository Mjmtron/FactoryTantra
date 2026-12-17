"""Runs the real Owner Console (HTML + JS) in jsdom against a live server on the test database."""
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path
import pytest
import uvicorn
from sqlalchemy import select, text
from app.main import app
from app.models import Company
from tests.test_integration import setup_factory

E2E = Path(__file__).parent / "console_e2e"
pytestmark = pytest.mark.skipif(not shutil.which("node") or not (E2E / "node_modules" / "jsdom").exists(),
                                reason="node + `npm install` in tests/console_e2e required")


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


@pytest.fixture()
def live(client, H, db):
    F = setup_factory(client, H, n_components=2, qty=4, sheets=2)
    db.execute(text("update companies set name = '<img src=x onerror=alert(1)>' where id = (select company_id from orders where id=:i)"), {"i": F["order"]["id"]})
    db.execute(text("update orders set expected_delivery = current_date - 3 where id=:i"), {"i": F["order"]["id"]})
    db.commit()
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="off"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    yield f"http://127.0.0.1:{port}", F
    server.should_exit = True
    t.join(5)


def test_owner_console_end_to_end(live):
    base, F = live
    r = subprocess.run(["node", "run.mjs", base, "owner", "Passw0rd!x", "employee", "Passw0rd!x", str(F["order"]["id"])],
                       cwd=E2E, capture_output=True, text=True, timeout=120)
    out = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else "{}"
    import json
    res = json.loads(out)
    failed = [x for x in res.get("results", []) if not x["ok"]]
    assert r.returncode == 0 and not failed, f"{failed}\n{r.stderr[-1500:]}"
    assert res["total"] >= 30
