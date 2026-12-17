"""Factory Tantra service runner (V4.0): the one supervisor behind the Windows startup task (and usable on Linux).

What it guarantees (each point is covered by tests/test_v4_service_runner.py):
  * ONE instance: an exclusive lock file; a second runner exits with code 2, and a server already answering on the port is never doubled.
  * waits for PostgreSQL: retries the database connection (backing off, logging) before the backend is started, so the boot order
    "PostgreSQL first, then Factory Tantra" holds even when both start at the same moment. It never gives up on its own.
  * starts the backend (uvicorn), waits until /status answers, and records READY in storage/service_state.json.
  * restarts the backend after any crash (backoff 1 s .. 60 s, reset after 2 stable minutes), after a hang (6 failed health probes in a row),
    and after the Developer "Restart backend service" action (the backend exits with code 3; ALLOW_SERVICE_RESTART is set for the child here).
  * clean shutdown: SIGTERM/SIGINT/Ctrl-Break or the file storage/stop.flag -> graceful stop of the backend (30 s), then exit 0.
  * logs: storage/logs/service.log (runner), storage/logs/server.log (backend output); rotated at start-up.
Usage:  python -m scripts.service_runner [--host 0.0.0.0] [--port 8000]      (stop: create storage/stop.flag, or send SIGTERM)
        python -m scripts.service_runner --status                              (prints the state; exit 0 = running and healthy)"""
from __future__ import annotations

import argparse
import json
import logging
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))
log = logging.getLogger("tantra.service")
EXIT_OK, EXIT_ALREADY, EXIT_PORT_BUSY, EXIT_DB_TIMEOUT = 0, 2, 3, 4


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def storage_dir() -> Path:
    from app.core.config import get_settings
    p = Path(get_settings().storage_dir)
    return p if p.is_absolute() else ROOT / p


class State:
    """storage/service_state.json: what server_status.ps1 and humans read. Written atomically."""
    def __init__(self, d: Path, port: int):
        self.path = d / "service_state.json"
        self.v = {"state": "starting", "runner_pid": os.getpid(), "child_pid": None, "started_at": _now(), "ready_at": None,
                  "restarts": 0, "last_exit_code": None, "last_event": "runner started", "port": port}

    def set(self, **kw):
        self.v.update(kw, updated_at=_now())
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.v, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)


def acquire_lock(path: Path):
    """Exclusive, OS-level lock held for the life of the process (released automatically if the process dies)."""
    f = open(path, "a+")
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(1024)        # lock a byte far beyond the pid text, so other programs (server_status.ps1) can still READ the pid at offset 0
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    f.seek(0)
    f.truncate()
    f.write(str(os.getpid()))
    f.flush()
    return f


def lock_is_held(path: Path) -> bool:
    if not path.exists():
        return False
    f = acquire_lock(path)
    if f is None:
        return True
    f.close()
    return False


def http_status(port: int, timeout: float = 3.0) -> dict | None:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/status", timeout=timeout) as r:
            return json.loads(r.read().decode())
    except Exception:  # noqa: BLE001
        return None


def port_in_use(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(1.0)
        return s.connect_ex(("127.0.0.1", port)) == 0


def db_reachable() -> bool:
    try:
        import psycopg
        from sqlalchemy.engine import make_url
        from app.core.config import get_settings
        u = make_url(get_settings().database_url).set(drivername="postgresql")
        with psycopg.connect(u.render_as_string(hide_password=False), connect_timeout=3) as c:
            c.execute("select 1")
        return True
    except Exception:  # noqa: BLE001
        return False


class Runner:
    def __init__(self, a):
        self.a = a
        self.d = storage_dir()
        self.stop = False
        self.child: subprocess.Popen | None = None
        self.state = State(self.d, a.port)

    # ---- signals / stop flag -------------------------------------------------------------------------------
    def want_stop(self) -> bool:
        if (self.d / "stop.flag").exists():
            self.stop = True
        return self.stop

    def _sig(self, *_):
        self.stop = True

    def sleep(self, secs: float) -> None:
        end = time.time() + secs
        while time.time() < end and not self.want_stop():
            time.sleep(min(0.25, max(0.0, end - time.time())))

    # ---- steps ---------------------------------------------------------------------------------------------
    def wait_for_database(self) -> bool:
        t0, attempt, last_log = time.time(), 0, 0.0
        self.state.set(state="waiting_database", last_event="waiting for PostgreSQL")
        while not self.want_stop():
            if db_reachable():
                if attempt:
                    log.info("PostgreSQL reachable after %.0f s", time.time() - t0)
                else:
                    log.info("PostgreSQL reachable")
                return True
            attempt += 1
            if time.time() - last_log > 30 or attempt == 1:
                log.warning("PostgreSQL not reachable yet (attempt %d, waiting %.0f s); will keep retrying", attempt, time.time() - t0)
                last_log = time.time()
            if self.a.wait_timeout and time.time() - t0 > self.a.wait_timeout:
                log.error("gave up waiting for PostgreSQL after %.0f s (--wait-timeout)", time.time() - t0)
                return False
            self.sleep(min(2 * attempt, 15))
        return False

    def start_child(self) -> None:
        logs = self.d / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        out = open(logs / "server.log", "ab")
        env = dict(os.environ, ALLOW_SERVICE_RESTART="true", PYTHONUNBUFFERED="1")
        cmd = [sys.executable, "-m", "uvicorn", "app.main:app", "--host", self.a.host, "--port", str(self.a.port),
               "--proxy-headers", "--forwarded-allow-ips", "127.0.0.1"]
        kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {}
        self.child = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=out, stderr=subprocess.STDOUT, **kw)
        self.state.set(state="starting", child_pid=self.child.pid, last_event="backend process started")
        log.info("backend started (pid %d) on %s:%d", self.child.pid, self.a.host, self.a.port)

    def wait_ready(self) -> bool:
        t0 = time.time()
        while time.time() - t0 < self.a.ready_timeout and not self.want_stop():
            if self.child.poll() is not None:
                return False
            s = http_status(self.a.port)
            if s and s.get("backend") == "ok":
                self.state.set(state="running", ready_at=_now(), last_event=f"READY (database {s.get('database')})")
                log.info("READY: backend answers /status (database %s, version %s)", s.get("database"), s.get("version"))
                return True
            time.sleep(0.5)
        return False

    def stop_child(self, why: str) -> int | None:
        c = self.child
        if c is None or c.poll() is not None:
            return None if c is None else c.returncode
        self.state.set(state="stopping", last_event=why)
        log.info("stopping backend (%s)", why)
        try:
            c.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGTERM)
            c.wait(timeout=self.a.stop_timeout)
        except Exception:  # noqa: BLE001
            log.warning("backend did not stop in %d s: killing it", self.a.stop_timeout)
            c.kill()
            c.wait(timeout=10)
        return c.returncode

    # ---- main loop -----------------------------------------------------------------------------------------
    def run(self) -> int:
        (self.d / "logs").mkdir(parents=True, exist_ok=True)
        (self.d / "stop.flag").unlink(missing_ok=True)
        signal.signal(signal.SIGINT, self._sig)
        signal.signal(signal.SIGTERM, self._sig)
        if hasattr(signal, "SIGBREAK"):
            signal.signal(signal.SIGBREAK, self._sig)
        backoff, restarts = 1, 0
        while not self.want_stop():
            if port_in_use(self.a.port):
                s = http_status(self.a.port)
                if s:
                    log.error("a Factory Tantra server already answers on port %d: not starting a second one", self.a.port)
                    self.state.set(state="stopped", last_event="refused: server already running on the port")
                    return EXIT_ALREADY
                log.error("port %d is used by another program: not starting", self.a.port)
                self.state.set(state="stopped", last_event="refused: port busy")
                return EXIT_PORT_BUSY
            if not self.wait_for_database():
                if self.want_stop():
                    break
                self.state.set(state="stopped", last_event="gave up waiting for PostgreSQL")
                return EXIT_DB_TIMEOUT
            t_start = time.time()
            self.start_child()
            ok = self.wait_ready()
            fails = 0
            if ok:
                while self.child.poll() is None and not self.want_stop():
                    self.sleep(self.a.probe_every)
                    if self.want_stop() or self.child.poll() is not None:
                        break
                    fails = 0 if http_status(self.a.port) else fails + 1
                    if fails >= self.a.hung_after:
                        log.error("backend alive but not answering /status %d times in a row: restarting it", fails)
                        self.stop_child("hung backend")
                        break
            else:
                log.error("backend did not become ready within %d s", self.a.ready_timeout)
            if self.want_stop():
                break
            code = self.stop_child("not ready") if self.child.poll() is None else self.child.returncode
            restarts += 1
            ran = time.time() - t_start
            backoff = 1 if ran > 120 else min(backoff * 2, 60)
            self.state.set(state="restarting", restarts=restarts, last_exit_code=code, child_pid=None,
                           last_event=f"backend exited (code {code}) after {ran:.0f} s; restarting in {backoff} s")
            log.warning("backend exited with code %s after %.0f s: restart #%d in %d s", code, ran, restarts, backoff)
            self.sleep(backoff)
        code = self.stop_child("shutdown requested")
        (self.d / "stop.flag").unlink(missing_ok=True)
        self.state.set(state="stopped", child_pid=None, last_exit_code=code, last_event="clean shutdown")
        log.info("service runner stopped cleanly")
        return EXIT_OK


def setup_logging(d: Path) -> None:
    logs = d / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    for name in ("server.log",):                     # rotate the backend output at start-up (it is opened in append mode)
        f = logs / name
        if f.exists() and f.stat().st_size > 5_000_000:
            f.replace(logs / (name + ".1"))
    h = RotatingFileHandler(logs / "service.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    root = logging.getLogger("tantra.service")
    root.setLevel(logging.INFO)
    root.addHandler(h)
    root.addHandler(logging.StreamHandler())


def status_main(a) -> int:
    d = storage_dir()
    sf = d / "service_state.json"
    st = json.loads(sf.read_text()) if sf.exists() else None
    alive = lock_is_held(d / "tantra.lock")
    http = http_status(a.port)
    out = {"runner_alive": alive, "state": st, "http_status": http}
    print(json.dumps(out, indent=1))
    return 0 if (alive and http and http.get("backend") == "ok") else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    p.add_argument("--wait-timeout", type=int, default=0, help="seconds to wait for PostgreSQL (0 = keep trying forever)")
    p.add_argument("--ready-timeout", type=int, default=120)
    p.add_argument("--stop-timeout", type=int, default=30)
    p.add_argument("--probe-every", type=float, default=10.0)
    p.add_argument("--hung-after", type=int, default=6)
    p.add_argument("--status", action="store_true")
    a = p.parse_args(argv)
    if a.status:
        return status_main(a)
    d = storage_dir()
    d.mkdir(parents=True, exist_ok=True)
    setup_logging(d)
    lock = acquire_lock(d / "tantra.lock")
    if lock is None:
        log.error("another service runner is already running (lock %s): exiting", d / "tantra.lock")
        return EXIT_ALREADY
    try:
        return Runner(a).run()
    finally:
        lock.close()


if __name__ == "__main__":
    sys.exit(main())
