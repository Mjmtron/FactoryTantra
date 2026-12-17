"""V4.0 Developer tooling: redaction, error capture, real server metrics, database inspection, Tailscale status.

Everything here reports REAL information or says plainly that it cannot be determined. Nothing is invented, no secrets or
filesystem paths leave this module, and nothing here can change business data."""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import time
import traceback as tb
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import SessionLocal, engine
from app.core.version import APP_VERSION

log = logging.getLogger("tantra.devtools")
PROCESS_STARTED = time.time()

# ---- redaction ---------------------------------------------------------------------------------------------
_PATTERNS = [
    (re.compile(r"(?i)(authorization\"?\s*[:=]\s*\"?)(bearer\s+)?[A-Za-z0-9._~+/=-]{8,}"), r"\1[REDACTED]"),
    (re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{6,}"), "[REDACTED-JWT]"),
    (re.compile(r"(?i)((?:password|passwd|pwd|secret|secret_key|token|access_token|refresh_token|api[_-]?key|pgpassword)\"?\s*[:=]\s*)(\"[^\"]*\"|'[^']*'|[^\s,;&}]+)"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(postgres(?:ql)?(?:\+\w+)?://[^:/\s]+:)[^@\s]+@"), r"\1[REDACTED]@"),
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "[EMAIL]"),
    (re.compile(r"(?<!\d)(?:\+?\d[\d\s-]{8,}\d)(?!\d)"), "[PHONE]"),
]
_WIN_PATH = re.compile(r"(?:[A-Za-z]:)?(?:[\\/][^\\/\s\"'<>|:*?]+){2,}")


def _short_path(m: re.Match) -> str:
    parts = [p for p in re.split(r"[\\/]", m.group(0)) if p]
    return ".../" + "/".join(parts[-2:])


def redact(value: str | None, limit: int = 8000) -> str:
    """Strip passwords, tokens, secrets, connection-string passwords, e-mail/phone-like strings and absolute directories."""
    s = value or ""
    st = get_settings()
    for secret in (st.secret_key,):
        if secret and len(secret) >= 6:
            s = s.replace(secret, "[REDACTED]")
    try:
        from sqlalchemy.engine import make_url
        pw = make_url(st.database_url).password
        if pw and len(pw) >= 4:
            s = s.replace(pw, "[REDACTED]")
    except Exception:  # noqa: BLE001 - redaction must never raise
        pass
    for rx, rep in _PATTERNS:
        s = rx.sub(rep, s)
    s = _WIN_PATH.sub(_short_path, s)
    return s[:limit]


# ---- error capture -----------------------------------------------------------------------------------------
def classify(exc: BaseException | None, path: str = "") -> str:
    from sqlalchemy.exc import SQLAlchemyError
    if isinstance(exc, SQLAlchemyError):
        return "database"
    if path.startswith("/excel") or path.startswith("/imports") or "import" in path:
        return "excel_import"
    if path.startswith("/drawings"):
        return "drawing_scan"
    return "api"


def record_error(category: str, exc: BaseException | None = None, *, message: str = "", request_id: str = "",
                 method: str = "", path: str = "", status_code: int | None = None, user_id: int | None = None) -> None:
    """Store a redacted error row. Never raises: the Error Centre must not be able to take the server down."""
    from app.models import ErrorEvent
    try:
        trace = "".join(tb.format_exception(type(exc), exc, exc.__traceback__)) if exc is not None else ""
        row = ErrorEvent(category=category, request_id=request_id[:40], method=method[:10], path=redact(path, 300),
                         status_code=status_code, exc_type=type(exc).__name__ if exc is not None else "",
                         message=redact(message or (str(exc) if exc else ""), 2000), traceback=redact(trace, 12000),
                         user_id=user_id)
        with SessionLocal() as db:
            db.add(row)
            db.commit()
    except Exception:  # noqa: BLE001
        log.warning("could not record error event", exc_info=True)


CLIENTS: dict[str, dict] = {}     # client platform -> {"version", "last_seen"}  (reported by the apps in request headers)


def note_client(platform: str, version: str) -> None:
    if platform in ("android", "desktop", "ios", "api-explorer") and re.fullmatch(r"[0-9A-Za-z.+-]{1,30}", version or ""):
        CLIENTS[platform] = {"version": version, "last_seen": datetime.now(timezone.utc).isoformat()}


def exit_process() -> None:   # separate function so tests can replace it
    os._exit(3)


# ---- background task state ---------------------------------------------------------------------------------
TASKS: dict[str, dict] = {}


def task_mark(name: str, ok: bool, error: str = "", interval_s: int | None = None) -> None:
    now = datetime.now(timezone.utc).isoformat()
    t = TASKS.setdefault(name, {"name": name, "runs": 0, "failures": 0, "last_run": None, "last_ok": None,
                                "last_error": "", "last_error_at": None, "interval_s": interval_s})
    t["runs"] += 1
    t["last_run"] = now
    if interval_s:
        t["interval_s"] = interval_s
    if ok:
        t["last_ok"] = now
    else:
        t["failures"] += 1
        t["last_error"], t["last_error_at"] = redact(error, 300), now


def task_status() -> list[dict]:
    out = []
    for t in TASKS.values():
        state = "failing" if t["last_error_at"] and (not t["last_ok"] or t["last_error_at"] > t["last_ok"]) else "ok"
        out.append({**t, "state": state})
    return sorted(out, key=lambda x: x["name"])


# ---- server metrics ----------------------------------------------------------------------------------------
_last_check: dict = {"at": None, "ok": None}


def _db_probe() -> dict:
    t0 = time.perf_counter()
    try:
        with engine.connect() as c:
            ver = c.execute(text("show server_version")).scalar()
            size = c.execute(text("select pg_database_size(current_database())")).scalar()
        return {"status": "ok", "version": ver, "size_bytes": int(size), "latency_ms": round((time.perf_counter() - t0) * 1000, 1)}
    except Exception as e:  # noqa: BLE001
        return {"status": "unavailable", "error": redact(f"{type(e).__name__}", 200), "latency_ms": None}


def system_health() -> dict:
    import psutil
    st = get_settings()
    storage = Path(st.storage_dir)
    disk_path = storage if storage.exists() else Path(".")
    du = shutil.disk_usage(disk_path)
    vm = psutil.virtual_memory()
    db = _db_probe()
    now = datetime.now(timezone.utc)
    _last_check["at"], _last_check["ok"] = now.isoformat(), db["status"] == "ok"
    return {
        "checked_at": now.isoformat(),
        "backend": {"status": "ok", "version": APP_VERSION, "process_uptime_s": int(time.time() - PROCESS_STARTED)},
        "postgresql": db,
        "cpu_percent": psutil.cpu_percent(interval=0.2),
        "cpu_count": psutil.cpu_count(logical=True),
        "ram": {"percent": vm.percent, "used_bytes": vm.used, "total_bytes": vm.total},
        "disk": {"percent": round(du.used / du.total * 100, 1), "free_bytes": du.free, "total_bytes": du.total, "scope": "storage drive"},
        "server_uptime_s": int(time.time() - psutil.boot_time()),
        "last_successful_health_check": _last_check["at"] if _last_check["ok"] else None,
        "background_tasks": task_status(),
    }


# ---- database inspector ------------------------------------------------------------------------------------
def alembic_state() -> dict:
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    root = Path(__file__).resolve().parents[2]
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "migrations"))
    script = ScriptDirectory.from_config(cfg)
    heads = list(script.get_heads())
    with engine.connect() as c:
        try:
            current = c.execute(text("select version_num from alembic_version")).scalar()
        except Exception:  # noqa: BLE001
            current = None
    history = []
    for rev in script.walk_revisions():
        history.append({"revision": rev.revision, "down_revision": rev.down_revision, "description": (rev.doc or "").splitlines()[0][:160] if rev.doc else ""})
    return {"current": current, "head": heads[0] if len(heads) == 1 else heads, "up_to_date": [current] == heads, "history": history}


def table_stats(db: Session) -> list[dict]:
    names = [r[0] for r in db.execute(text("select tablename from pg_tables where schemaname='public' order by tablename"))]
    out = []
    db.execute(text("set local statement_timeout = 5000"))
    for n in names:
        try:
            cnt = db.execute(text(f'select count(*) from "{n}"')).scalar()   # n comes from pg_tables, never from the client
            size = db.execute(text("select pg_total_relation_size(quote_ident(:n))"), {"n": n}).scalar()
            out.append({"table": n, "rows": int(cnt), "size_bytes": int(size)})
        except Exception:  # noqa: BLE001
            db.rollback()
            db.execute(text("set local statement_timeout = 5000"))
            out.append({"table": n, "rows": None, "size_bytes": None, "note": "count timed out"})
    return out


def integrity_checks(db: Session) -> list[dict]:
    checks = []

    def add(name, ok, detail=""):
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    try:
        add("Database connection", db.execute(text("select 1")).scalar() == 1)
        inv = db.execute(text("select count(*) from pg_index i join pg_class c on c.oid=i.indrelid join pg_namespace n on n.oid=c.relnamespace "
                              "where n.nspname='public' and (not i.indisvalid or not i.indisready)")).scalar()
        add("All indexes valid", inv == 0, f"{inv} invalid index(es)" if inv else "")
        st = alembic_state()
        add("Schema at latest migration", st["up_to_date"], f"current {st['current']}, head {st['head']}")
        convals = db.execute(text("select count(*) from pg_constraint where not convalidated")).scalar()
        add("All constraints validated", convals == 0, f"{convals} not validated" if convals else "")
        neg = db.execute(text("select count(*) from components where completed_qty < 0 or rejected_qty < 0 or required_qty <= 0")).scalar()
        add("Component quantities sane", neg == 0, f"{neg} component(s) with impossible quantities" if neg else "")
        dup_users = db.execute(text("select count(*) from (select lower(username) from users group by 1 having count(*)>1) x")).scalar()
        add("Usernames unique (case-insensitive)", dup_users == 0)
    except Exception as e:  # noqa: BLE001
        db.rollback()
        add("Integrity checks could run", False, redact(type(e).__name__))
    return checks


# ---- Tailscale ---------------------------------------------------------------------------------------------
def _tailscale_binary() -> str | None:
    found = shutil.which("tailscale")
    if found:
        return found
    for cand in (r"C:\Program Files\Tailscale\tailscale.exe", r"C:\Program Files (x86)\Tailscale\tailscale.exe", "/usr/bin/tailscale",
                 "/usr/local/bin/tailscale", "/Applications/Tailscale.app/Contents/MacOS/Tailscale"):
        if os.path.exists(cand):
            return cand
    return None


def tailscale_status() -> dict:
    """Verified state only: it is read from the installed Tailscale client (`tailscale status --json`). If the client is missing or
    does not answer, the state is reported as 'unknown' and the reason is given; it is never guessed."""
    exe = _tailscale_binary()
    if not exe:
        return {"state": "unknown", "installed": False,
                "detail": "The Tailscale client was not found on this server computer, so its state cannot be verified from here."}
    try:
        r = subprocess.run([exe, "status", "--json"], capture_output=True, text=True, timeout=8)
    except (subprocess.TimeoutExpired, OSError) as e:
        return {"state": "unknown", "installed": True, "detail": f"The Tailscale client did not answer ({type(e).__name__})."}
    if r.returncode != 0 and not r.stdout.strip():
        return {"state": "unknown", "installed": True, "detail": redact((r.stderr or "tailscale status failed").strip(), 300)}
    try:
        j = json.loads(r.stdout)
    except ValueError:
        return {"state": "unknown", "installed": True, "detail": "Unreadable output from the Tailscale client."}
    backend = j.get("BackendState", "")
    me = j.get("Self") or {}
    peers = [{"host": p.get("HostName", ""), "os": p.get("OS", ""), "online": bool(p.get("Online")), "last_seen": p.get("LastSeen")}
             for p in (j.get("Peer") or {}).values()]
    return {"state": "connected" if backend == "Running" else "disconnected", "installed": True, "backend_state": backend,
            "tailscale_ips": me.get("TailscaleIPs", []), "magicdns_name": (me.get("DNSName") or "").rstrip("."),
            "tailnet": (j.get("CurrentTailnet") or {}).get("Name", ""), "peers": sorted(peers, key=lambda p: (not p["online"], p["host"])),
            "detail": ""}


def sensitive_free_logs(lines: int = 200) -> list[str]:
    f = Path(get_settings().storage_dir) / "logs" / "tantra.log"
    if not f.exists():
        return []
    with open(f, "rb") as fh:
        fh.seek(0, os.SEEK_END)
        size = fh.tell()
        fh.seek(max(0, size - 200_000))
        data = fh.read().decode("utf-8", errors="replace")
    return [redact(x, 600) for x in data.splitlines()[-max(1, min(lines, 500)):]]
