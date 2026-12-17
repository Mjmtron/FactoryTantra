"""V4.0 service runner: the supervisor behind the Windows startup task. These tests start REAL processes (runner -> uvicorn -> PostgreSQL):
single instance, waiting for PostgreSQL, READY detection, crash/hang/Developer-restart recovery, clean shutdown, state and logs.
Windows-specific parts (Task Scheduler, service account) are NOT covered here; see Windows_Service_Management.md."""
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
import pytest

from tests.conftest import make_user

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(os.name == "nt", reason="process-signal tests are POSIX-only")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Svc:
    def __init__(self, tmp, port, db_url=None, extra=()):
        self.tmp, self.port = Path(tmp), port
        self.env = dict(os.environ, STORAGE_DIR=str(self.tmp), SECRET_KEY="test-secret", BCRYPT_ROUNDS="4")
        if db_url:
            self.env["DATABASE_URL"] = db_url
        self.cmd = [sys.executable, "-m", "scripts.service_runner", "--host", "127.0.0.1", "--port", str(port), "--probe-every", "1",
                    "--hung-after", "3", "--stop-timeout", "4", "--ready-timeout", "60", *extra]
        self.p = None

    def start(self):
        self.p = subprocess.Popen(self.cmd, cwd=ROOT, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        return self

    def state(self):
        f = self.tmp / "service_state.json"
        try:
            return json.loads(f.read_text())
        except (OSError, ValueError):
            return {}

    def wait(self, pred, timeout=60, what=""):
        t0 = time.time()
        while time.time() - t0 < timeout:
            st = self.state()
            if pred(st):
                return st
            if self.p.poll() is not None and not pred(st):
                break
            time.sleep(0.3)
        raise AssertionError(f"timeout waiting for {what}; state={self.state()}; runner rc={self.p.poll()}; log={self.log()[-600:]}")

    def log(self):
        f = self.tmp / "logs" / "service.log"
        return f.read_text() if f.exists() else ""

    def stop(self):
        if self.p and self.p.poll() is None:
            (self.tmp / "stop.flag").write_text("1")
            try:
                self.p.wait(timeout=40)
            except subprocess.TimeoutExpired:
                self.p.kill()
        pid = self.state().get("child_pid")
        if pid:
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass


@pytest.fixture()
def svc(tmp_path, client):          # `client` guarantees the migrated test schema
    s = Svc(tmp_path, free_port())
    yield s
    s.stop()


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def test_start_ready_status_and_clean_shutdown(svc):
    svc.start()
    st = svc.wait(lambda s: s.get("state") == "running", 60, "READY")
    assert st["ready_at"] and st["child_pid"] and st["runner_pid"] == svc.p.pid
    j = httpx.get(f"http://127.0.0.1:{svc.port}/status").json()
    assert j == {"backend": "ok", "database": "ok", "version": "4.0.0"}
    assert "PostgreSQL reachable" in svc.log() and "READY" in svc.log()
    chk = subprocess.run([*svc.cmd[:3], "--port", str(svc.port), "--status"], cwd=ROOT, env=svc.env, capture_output=True, text=True)
    assert chk.returncode == 0 and json.loads(chk.stdout)["runner_alive"] is True
    child = st["child_pid"]
    (svc.tmp / "stop.flag").write_text("1")                      # what stop_server.ps1 does
    assert svc.p.wait(timeout=40) == 0
    assert not alive(child)
    end = svc.state()
    assert end["state"] == "stopped" and end["last_event"] == "clean shutdown"
    with pytest.raises(httpx.HTTPError):
        httpx.get(f"http://127.0.0.1:{svc.port}/status", timeout=2)
    assert (svc.tmp / "logs" / "server.log").exists()
    after = subprocess.run([*svc.cmd[:3], "--port", str(svc.port), "--status"], cwd=ROOT, env=svc.env, capture_output=True, text=True)
    assert after.returncode == 1                                 # not running -> unhealthy exit code


def test_sigterm_also_shuts_down_cleanly(svc):
    svc.start()
    st = svc.wait(lambda s: s.get("state") == "running", 60, "READY")
    svc.p.send_signal(signal.SIGTERM)
    assert svc.p.wait(timeout=40) == 0 and not alive(st["child_pid"])


def test_second_runner_is_refused_while_one_runs(svc):
    svc.start()
    svc.wait(lambda s: s.get("state") == "running", 60, "READY")
    second = subprocess.run(svc.cmd, cwd=ROOT, env=svc.env, capture_output=True, text=True, timeout=30)
    assert second.returncode == 2 and "already running" in (second.stdout + svc.log())
    assert httpx.get(f"http://127.0.0.1:{svc.port}/status").status_code == 200     # the first one is untouched


def test_runner_never_doubles_a_server_already_on_the_port(tmp_path, client):
    port = free_port()
    import http.server
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
            self.wfile.write(b'{"backend":"ok","database":"ok","version":"x"}')
        def log_message(self, *a): pass
    srv = http.server.HTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        s = Svc(tmp_path, port).start()
        assert s.p.wait(timeout=30) == 2 and s.state()["last_event"].startswith("refused: server already running")
    finally:
        srv.shutdown()
    port2 = free_port()
    blocker = socket.socket(); blocker.bind(("127.0.0.1", port2)); blocker.listen(1)
    try:
        s2 = Svc(tmp_path / "b", port2); (tmp_path / "b").mkdir(); s2.start()
        assert s2.p.wait(timeout=30) == 3 and "another program" in s2.log()
    finally:
        blocker.close()


def test_gives_up_only_when_told_to_and_logs_the_retries(tmp_path, client):
    dead = "postgresql+psycopg://tantra:x@127.0.0.1:1/none"
    s = Svc(tmp_path, free_port(), db_url=dead, extra=("--wait-timeout", "5")).start()
    assert s.p.wait(timeout=40) == 4
    assert "PostgreSQL not reachable yet" in s.log() and "gave up waiting" in s.log()
    assert s.state()["state"] == "stopped"


def test_waits_for_postgres_that_arrives_late_then_starts(tmp_path, client):
    """PostgreSQL 'starts' 4 seconds after the runner (a TCP forwarder to the real database appears late)."""
    port_db = free_port()
    real = os.environ["DATABASE_URL"]
    from sqlalchemy.engine import make_url
    u = make_url(real)
    via = u.set(host="127.0.0.1", port=port_db).render_as_string(hide_password=False)
    s = Svc(tmp_path, free_port(), db_url=via).start()
    s.wait(lambda st: st.get("state") == "waiting_database", 30, "waiting_database")
    stop_fwd = threading.Event()
    def forward():
        ls = socket.socket(); ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); ls.bind(("127.0.0.1", port_db)); ls.listen(20); ls.settimeout(0.5)
        def pipe(a, b):
            try:
                while (d := a.recv(65536)):
                    b.sendall(d)
            except OSError:
                pass
            finally:
                for x in (a, b):
                    try: x.close()
                    except OSError: pass
        while not stop_fwd.is_set():
            try:
                c, _ = ls.accept()
            except socket.timeout:
                continue
            r = socket.create_connection((u.host or "localhost", u.port or 5432))
            threading.Thread(target=pipe, args=(c, r), daemon=True).start(); threading.Thread(target=pipe, args=(r, c), daemon=True).start()
        ls.close()
    time.sleep(4)
    t = threading.Thread(target=forward, daemon=True); t.start()
    try:
        st = s.wait(lambda x: x.get("state") == "running", 70, "READY after late database")
        assert "PostgreSQL reachable after" in s.log() and "PostgreSQL not reachable yet" in s.log()
        assert st["restarts"] == 0
    finally:
        s.stop(); stop_fwd.set()


def test_backend_crash_is_recovered_automatically(svc):
    svc.start()
    st = svc.wait(lambda s: s.get("state") == "running", 60, "READY")
    first = st["child_pid"]
    os.kill(first, signal.SIGKILL)                               # intentional service failure
    st2 = svc.wait(lambda s: s.get("state") == "running" and s.get("child_pid") not in (None, first), 60, "recovery")
    assert st2["restarts"] == 1 and st2["last_exit_code"] in (-9, 137)
    assert httpx.get(f"http://127.0.0.1:{svc.port}/status").json()["backend"] == "ok"
    assert "restart #1" in svc.log()


def test_hung_backend_is_detected_and_restarted(svc):
    svc.start()
    st = svc.wait(lambda s: s.get("state") == "running", 60, "READY")
    first = st["child_pid"]
    os.kill(first, signal.SIGSTOP)                               # alive but frozen: no HTTP answers
    st2 = svc.wait(lambda s: s.get("state") == "running" and s.get("child_pid") not in (None, first), 90, "hang recovery")
    assert "not answering /status" in svc.log() and st2["restarts"] >= 1
    time.sleep(1)
    assert not alive(first)                                      # the frozen process was killed, not left behind


def test_developer_restart_button_really_restarts_the_backend(svc, db):
    make_user(db, "devsvc", "developer", password="Str0ngDevPassw0rd")
    svc.start()
    st = svc.wait(lambda s: s.get("state") == "running", 60, "READY")
    base = f"http://127.0.0.1:{svc.port}"
    tok = httpx.post(f"{base}/auth/login", json={"username": "devsvc", "password": "Str0ngDevPassw0rd"}).json()["access_token"]
    r = httpx.post(f"{base}/dev/maintenance/restart-service", json={"confirm": "RESTART", "reason": "e2e service restart"}, headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200 and r.json()["restarting"] is True      # allowed because the runner sets ALLOW_SERVICE_RESTART
    first = st["child_pid"]
    st2 = svc.wait(lambda s: s.get("state") == "running" and s.get("child_pid") not in (None, first), 90, "restart via developer action")
    assert st2["last_exit_code"] == 3 and st2["restarts"] == 1
    assert httpx.get(f"{base}/status").json()["backend"] == "ok"
    from sqlalchemy import select
    from app.models import AuditLog
    db.expire_all()
    assert "dev.restart" in [a.action for a in db.scalars(select(AuditLog))]        # the privileged action was audited
