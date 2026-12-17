"""V4.0 Developer Console API (technical operations only).

Design rules, enforced here and covered by tests/test_v4_developer.py:
- every endpoint needs a dev.* permission; the developer role holds NO business permission and the owner gets no dev.* grant automatically;
- everything shown is real data (psutil, PostgreSQL, the Tailscale client); what cannot be verified is reported as 'unknown';
- no raw SQL execution, no environment variables, no secrets, no filesystem browsing, no server paths in responses;
- the API probe performs GET requests only, as the calling developer, against registered routes;
- dangerous operations need an explicit confirmation value and are written to the audit log (also when they fail)."""
from __future__ import annotations

import asyncio
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require
from app.core.config import get_settings
from app.core.db import get_db
from app.core.version import APP_VERSION, RELEASE_NAME, UPGRADED_FROM
from app.models import DrawingFolder, ErrorEvent, User
from app.services import devtools as dt
from app.services.audit import audit
from app.services.settings import get_setting

router = APIRouter(prefix="/dev", tags=["developer"])
public = APIRouter(tags=["system"])
CATEGORIES = ("api", "database", "worker", "drawing_scan", "excel_import", "application")


# ---- public minimal status (works for emergency diagnostics when login is impossible) ----------------------
@public.get("/status")
def public_status():
    """Reveals only: is the backend up, can it reach PostgreSQL, which version. No secrets, no paths, no user data."""
    db = dt._db_probe()
    return {"backend": "ok", "database": db["status"], "version": APP_VERSION}


# ---- health / versions -----------------------------------------------------------------------------------
@router.get("/health")
def health(_: User = Depends(require("dev.health"))):
    return dt.system_health()


def _desktop_version() -> dict:
    f = Path(__file__).resolve().parents[1] / "web" / "desktop" / "version.json"
    try:
        import json
        j = json.loads(f.read_text(encoding="utf-8"))
        return {"version": j.get("version"), "built_at": j.get("built_at"), "present": True}
    except (OSError, ValueError):
        return {"version": None, "present": False, "note": "The desktop frontend build is not installed on this server."}


@router.get("/versions")
def versions(db: Session = Depends(get_db, scope="function"), _: User = Depends(require("dev.health"))):
    mig = dt.alembic_state()
    return {"release": RELEASE_NAME, "backend": APP_VERSION, "upgraded_from": UPGRADED_FROM,
            "desktop_frontend": _desktop_version(),
            "android_clients_seen_since_server_start": dt.CLIENTS,
            "database_migration": {"current": mig["current"], "head": mig["head"], "up_to_date": mig["up_to_date"]},
            "installation": {"version": get_setting(db, "install.version", "") or None,
                             "installed_at": get_setting(db, "install.first_seen_at", "") or None,
                             "last_upgrade_at": get_setting(db, "install.upgraded_at", "") or None,
                             "previous_version": get_setting(db, "install.previous_version", "") or None}}


# ---- error centre ----------------------------------------------------------------------------------------
def _err(e: ErrorEvent, full: bool = False) -> dict:
    d = {"id": e.id, "at": e.created_at, "category": e.category, "request_id": e.request_id, "method": e.method, "path": e.path,
         "status_code": e.status_code, "exc_type": e.exc_type, "message": e.message}
    if full:
        d["traceback"] = e.traceback
    return d


@router.get("/errors")
def errors(category: str | None = None, hours: int = 168, limit: int = 100, before_id: int | None = None,
           db: Session = Depends(get_db, scope="function"), _: User = Depends(require("dev.errors"))):
    if category and category not in CATEGORIES:
        raise HTTPException(422, f"category must be one of {', '.join(CATEGORIES)}")
    q = select(ErrorEvent).where(ErrorEvent.created_at >= datetime.now(timezone.utc) - timedelta(hours=max(1, min(hours, 24 * 90))))
    if category:
        q = q.where(ErrorEvent.category == category)
    if before_id:
        q = q.where(ErrorEvent.id < before_id)
    rows = db.scalars(q.order_by(ErrorEvent.id.desc()).limit(max(1, min(limit, 500)))).all()
    counts = dict(db.execute(select(ErrorEvent.category, func.count()).where(
        ErrorEvent.created_at >= datetime.now(timezone.utc) - timedelta(hours=24)).group_by(ErrorEvent.category)).all())
    return {"last_24h_by_category": counts, "items": [_err(r) for r in rows]}


@router.get("/errors/{eid}")
def error_detail(eid: int, db: Session = Depends(get_db, scope="function"), _: User = Depends(require("dev.errors"))):
    e = db.get(ErrorEvent, eid)
    if not e:
        raise HTTPException(404, "Error event not found")
    return _err(e, full=True)


# ---- API explorer ----------------------------------------------------------------------------------------
_PROBE_DENY_PREFIX = ("/dev", "/auth", "/files", "/owner-console", "/desktop", "/docs", "/openapi", "/redoc", "/status", "/health")
_PROBE_DENY_SUFFIX = ("/file", "/download", ".png", ".pdf", "/export", "/page")


def _catalog(request: Request) -> list[dict]:
    """Registered routes, read from the application's own OpenAPI document (stable across FastAPI versions)."""
    out = []
    for path, ops in (request.app.openapi().get("paths") or {}).items():
        methods = sorted(m.upper() for m in ops if m.lower() in ("get", "post", "put", "patch", "delete"))
        first = next(iter(ops.values()), {})
        desc = (first.get("description") or first.get("summary") or "").strip().split("\n\n")[0][:300]
        out.append({"path": path, "methods": methods, "name": first.get("operationId", ""), "description": desc,
                    "tags": first.get("tags", []), "probeable": "GET" in methods and not _denied(path)})
    return sorted(out, key=lambda x: x["path"])


@router.get("/routes")
def list_routes(request: Request, q: str = "", _: User = Depends(require("dev.api"))):
    ql = q.lower()
    return [r for r in _catalog(request) if not ql or ql in r["path"].lower() or ql in r["name"].lower()]


def _denied(path: str) -> bool:
    return path.startswith(_PROBE_DENY_PREFIX) or path.endswith(_PROBE_DENY_SUFFIX)


def _match_route(request: Request, path: str) -> str | None:
    best = None
    for r in _catalog(request):
        if "GET" not in r["methods"]:
            continue
        rx = "^" + re.sub(r"\\\{[^}]+\\\}", r"[^/]+", re.escape(r["path"])) + "$"
        if re.match(rx, path):
            if best is None or r["path"].count("{") < best.count("{"):
                best = r["path"]
    return best


class ProbeIn(BaseModel):
    path: str = Field(min_length=1, max_length=400)       # concrete path, e.g. /orders/12 ; query string allowed


@router.post("/api-probe")
async def api_probe(body: ProbeIn, request: Request, user: User = Depends(require("dev.api"))):
    """GET-only probe of a registered route, executed as the calling developer (same token, same permissions)."""
    import httpx
    raw = body.path.strip()
    if not raw.startswith("/") or "://" in raw or "\\" in raw or ".." in raw:
        raise HTTPException(422, "Give a path on this server, starting with /")
    path, _, query = raw.partition("?")
    if _denied(path):
        raise HTTPException(403, "This endpoint cannot be probed from the API Explorer")
    match = _match_route(request, path)
    if match is None:
        raise HTTPException(404, "No registered GET route matches that path")
    headers = {"Authorization": request.headers.get("authorization", ""), "X-Client-Platform": "api-explorer"}
    t0 = time.perf_counter()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=request.app), base_url="http://internal", timeout=15) as c:
        try:
            r = await c.get(path, params=dict(p.split("=", 1) if "=" in p else (p, "") for p in query.split("&") if p), headers=headers)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, f"The probe failed before a response was produced: {type(e).__name__}")
    ms = round((time.perf_counter() - t0) * 1000, 1)
    ctype = r.headers.get("content-type", "")
    preview = dt.redact(r.text[:6000], 4000) if ("json" in ctype or "text" in ctype) else f"[{ctype or 'binary'} response, {len(r.content)} bytes]"
    from app.core.db import SessionLocal
    with SessionLocal() as adb:   # separate short transaction for the audit row (this endpoint holds no request session)
        audit(adb, user, "dev.api_probe", "api", path, {"status": r.status_code, "ms": ms})
        adb.commit()
    return {"route": match, "status_code": r.status_code, "elapsed_ms": ms, "content_type": ctype, "bytes": len(r.content),
            "body_preview": preview, "truncated": len(r.text) > 4000,
            "diagnosis": {401: "Not authenticated (token missing or expired)", 403: "Your developer role lacks permission for this endpoint (by design: financial data and owner-only actions are reserved for the Owner)",
                          404: "Resource not found", 422: "Request parameters invalid", 429: "Rate limit reached"}.get(r.status_code, "Server error: see the Error Centre" if r.status_code >= 500 else "")}


# ---- database inspector ----------------------------------------------------------------------------------
@router.get("/database")
def database(db: Session = Depends(get_db, scope="function"), _: User = Depends(require("dev.database"))):
    probe = dt._db_probe()
    tables = dt.table_stats(db)
    mig = dt.alembic_state()
    from app.services import storage_guardian as sg
    ov = sg.backup_overview(db)
    last = ov.get("last_valid")
    return {"connection": probe, "migration": {"current": mig["current"], "head": mig["head"], "up_to_date": mig["up_to_date"],
                                                 "history": mig["history"]},
            "tables": tables, "table_count": len(tables), "database_size_bytes": probe.get("size_bytes"),
            "backup": {"last_valid": ({"name": last["name"], "created": last["created"], "bytes": last["bytes"]} if last else None),
                       "warnings": ov["warnings"]},
            "access": "read-only; no SQL console is provided"}


@router.get("/database/integrity")
def database_integrity(db: Session = Depends(get_db, scope="function"), _: User = Depends(require("dev.database"))):
    checks = dt.integrity_checks(db)
    return {"ok": all(c["ok"] for c in checks), "checks": checks, "checked_at": datetime.now(timezone.utc)}


# ---- network monitor -------------------------------------------------------------------------------------
@router.get("/network")
def network(request: Request, db: Session = Depends(get_db, scope="function"), _: User = Depends(require("dev.network"))):
    from app.models import UserSession
    last = db.scalar(select(func.max(UserSession.created_at)))
    return {"tailscale": dt.tailscale_status(),
            "backend": {"reachable": True, "note": "You are connected to it right now (this request arrived)."},
            "api": {"status": "ok", "version": APP_VERSION},
            "request_seen_as": {"scheme": request.url.scheme, "host_header": request.headers.get("host", "")},
            "last_successful_login": last,
            "last_successful_login_note": "Time of the most recent login on any device. The server does not record whether a login came through Tailscale.",
            "authorization_note": "Being connected to Tailscale never grants access to Factory Tantra: every request still needs a valid login and role permission."}


# ---- emergency diagnostics -------------------------------------------------------------------------------
def build_findings(db: Session) -> list[dict]:
    st = get_settings()
    out: list[dict] = []

    def add(sev, key, title, detail, rec=""):
        out.append({"severity": sev, "key": key, "title": title, "detail": detail, "recommendation": rec})

    h = dt.system_health()
    if h["postgresql"]["status"] != "ok":
        add("critical", "postgres_down", "PostgreSQL unavailable", "The backend cannot reach the database.",
            "On the server: run server_status.ps1, then start the PostgreSQL service (Services > postgresql-x64-*). Check disk space first.")
    disk = h["disk"]["percent"]
    if disk >= 95:
        add("critical", "disk_full", f"Disk {disk}% full", "The storage drive is almost full; backups and uploads can fail.", "Free space: run Storage Management clean-up, move old backups off the drive.")
    elif disk >= st.sg_warn_disk_pct:
        add("warning", "disk_high", f"Disk {disk}% full", "Disk usage is above the warning threshold.", "Open Storage Management and review the clean-up plan.")
    if h["ram"]["percent"] >= 92:
        add("warning", "ram_high", f"Memory {h['ram']['percent']}% used", "The server is short of memory.", "Check for other programs on the server computer; restart the backend during a quiet period.")
    if h["cpu_percent"] >= 95:
        add("warning", "cpu_high", f"CPU {h['cpu_percent']}%", "Sustained high CPU can slow every client.", "Check the Error Centre and background tasks for loops; look at running processes on the server.")
    for t in h["background_tasks"]:
        if t["state"] == "failing":
            add("warning", f"task_{t['name']}", f"Background task '{t['name']}' is failing", t["last_error"] or "Last run failed.",
                "Open the Error Centre (category worker/drawing_scan) for the traceback; restart the backend if it persists.")
    mig = dt.alembic_state()
    if not mig["up_to_date"]:
        add("critical", "migration", "Database schema is not at the latest migration", f"current {mig['current']}, expected {mig['head']}",
            "Run the upgrade steps (Update_and_Upgrade guide): stop server, backup, alembic upgrade head.")
    from app.services import storage_guardian as sg
    ov = sg.backup_overview(db)
    lv = ov.get("last_valid")
    if not lv:
        add("critical", "no_backup", "No valid backup exists", "; ".join(ov["warnings"]) or "No backup passed verification.", "Trigger a backup now (Maintenance Centre) and verify it.")
    else:
        age_h = (datetime.now(timezone.utc) - datetime.fromisoformat(lv["created"])).total_seconds() / 3600
        if age_h > max(st.sg_require_backup_hours, 1):
            add("warning", "backup_old", f"Last valid backup is {int(age_h)} h old", "Backups are older than the configured limit.", "Trigger a backup and check the scheduled backup task.")
    n_err = db.scalar(select(func.count()).select_from(ErrorEvent).where(ErrorEvent.created_at >= datetime.now(timezone.utc) - timedelta(hours=1))) or 0
    if n_err >= 20:
        add("critical", "error_burst", f"{n_err} errors in the last hour", "An unusual number of server errors.", "Open the Error Centre and group by request path.")
    elif n_err:
        add("info", "recent_errors", f"{n_err} error(s) in the last hour", "See the Error Centre.", "")
    ts = dt.tailscale_status()
    if ts["state"] == "disconnected":
        add("warning", "tailscale_down", "Tailscale is not connected on the server", f"Client state: {ts.get('backend_state')}", "Open Tailscale on the server computer and sign in / reconnect; check internet access.")
    elif ts["state"] == "unknown":
        add("info", "tailscale_unknown", "Tailscale state cannot be verified", ts["detail"], "")
    bad = [f for f in db.scalars(select(DrawingFolder).where(DrawingFolder.is_active)) if f.verify_state in ("missing", "unreadable", "unavailable")]
    if bad:
        add("warning", "drawing_folder", f"{len(bad)} drawing folder(s) not accessible", "Workers will see drawings as unavailable.", "Check the drive/share is online and the service account can read it.")
    return out


@router.get("/diagnostics")
def diagnostics(db: Session = Depends(get_db, scope="function"), _: User = Depends(require("dev.health"))):
    f = build_findings(db)
    order = {"critical": 0, "warning": 1, "info": 2}
    f.sort(key=lambda x: order[x["severity"]])
    worst = f[0]["severity"] if f else "ok"
    return {"overall": worst, "findings": f, "checked_at": datetime.now(timezone.utc)}


# ---- maintenance centre ----------------------------------------------------------------------------------
class ConfirmIn(BaseModel):
    confirm: str = Field(default="", max_length=40)
    reason: str = Field(default="", max_length=300)


def _need(body: ConfirmIn, word: str):
    if body.confirm != word:
        raise HTTPException(409, f"Confirmation required: send confirm=\"{word}\"")


@router.post("/maintenance/health-check")
def run_health(db: Session = Depends(get_db, scope="function"), u: User = Depends(require("dev.maintenance"))):
    audit(db, u, "dev.health_check", "system")
    return {"health": dt.system_health(), "diagnostics": diagnostics(db, u)}


@router.post("/maintenance/integrity-check")
def run_integrity(db: Session = Depends(get_db, scope="function"), u: User = Depends(require("dev.maintenance"))):
    audit(db, u, "dev.integrity_check", "database")
    return database_integrity(db, u)


@router.post("/maintenance/backup")
def trigger_backup(body: ConfirmIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("dev.maintenance"))):
    _need(body, "BACKUP")
    audit(db, u, "dev.backup_start", "backup", "", {"reason": body.reason})
    db.commit()
    from scripts.backup import make_backup
    try:
        target = make_backup()
    except SystemExit as e:        # make_backup reports failure through sys.exit(message)
        audit(db, u, "dev.backup_failed", "backup", "", {"error": dt.redact(str(e), 300)})
        db.commit()
        dt.record_error("application", message=f"Backup failed: {e}")
        raise HTTPException(500, dt.redact(f"Backup failed: {e}", 400))
    from app.services.storage_guardian import verify_backup
    v = verify_backup(target)
    audit(db, u, "dev.backup_done", "backup", target.name, {"verified": v["ok"], "bytes": v["bytes"]})
    return {"name": target.name, "verified": v["ok"], "problems": v["problems"], "bytes": v["bytes"], "created": v["created"]}


@router.get("/maintenance/backups")
def backup_history(db: Session = Depends(get_db, scope="function"), _: User = Depends(require("dev.maintenance"))):
    from app.services import storage_guardian as sg
    ov = sg.backup_overview(db)
    return {"backups": [{k: b[k] for k in ("name", "ok", "problems", "bytes", "created", "location", "deep_checked")} for b in ov["backups"]],
            "warnings": ov["warnings"], "has_secondary_location": bool(ov["secondary_dir"]),
            "restore": "Database restore is deliberately NOT available through the API. Use the documented command-line procedure "
                       "(stop the server, scripts.restore with --yes; a safety backup is taken first). See the Backup_and_Restore guide."}


@router.post("/maintenance/verify-backup")
def verify_one_backup(body: dict, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("dev.maintenance"))):
    """Deep verification of one named backup (restore readiness check). Does not change anything."""
    from app.services import storage_guardian as sg
    name = str(body.get("name", ""))
    if not re.fullmatch(r"tantra_[A-Za-z0-9_]+\.zip", name):
        raise HTTPException(422, "Invalid backup name")
    try:
        path = sg._backup_path(db, name, body.get("location", "primary"))
    except Exception:  # noqa: BLE001
        raise HTTPException(404, "Backup not found")
    audit(db, u, "dev.backup_verify", "backup", name)
    return sg.verify_backup(path, deep=True)


@router.get("/maintenance/drawing-scanner")
def drawing_scanner(db: Session = Depends(get_db, scope="function"), _: User = Depends(require("dev.maintenance"))):
    folders = db.scalars(select(DrawingFolder).order_by(DrawingFolder.id)).all()
    from app.models import DrawingFile
    counts = dict(db.execute(select(DrawingFile.status, func.count()).group_by(DrawingFile.status)).all())
    return {"interval_minutes": get_settings().drawing_scan_minutes,
            "task": next((t for t in dt.task_status() if t["name"] == "drawing_scan"), None),
            "folders": [{"id": f.id, "label": f.label, "active": f.is_active, "last_scan_at": f.last_scan_at, "last_scan_error": dt.redact(f.last_scan_error, 200),
                         "verify_state": f.verify_state} for f in folders],
            "files_by_status": counts}


@router.get("/maintenance/logs")
def service_logs(lines: int = 200, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("dev.maintenance"))):
    audit(db, u, "dev.logs_view", "logs", "", {"lines": lines})
    return {"lines": dt.sensitive_free_logs(lines), "note": "Redacted: secrets, e-mail/phone-like text and directories are removed."}


@router.get("/maintenance/updates")
def updates(_: User = Depends(require("dev.maintenance"))):
    """No online update feed exists (the system is self-hosted and cloud-free): updates are applied manually from a release package."""
    return {"mechanism": "manual", "installed": APP_VERSION, "update_available": None,
            "note": "Factory Tantra has no online update service. Updates are installed from a release ZIP (see Update_and_Upgrade). "
                    "This panel therefore cannot tell you whether a newer release exists."}


@router.post("/maintenance/restart-service")
def restart_service(body: ConfirmIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("dev.service"))):
    """Ends the backend process cleanly after the response is sent. The Windows service / scheduled task configured by
    install_service.ps1 restarts it automatically. Disabled unless ALLOW_SERVICE_RESTART=true (i.e. a supervisor is in place)."""
    _need(body, "RESTART")
    if len(body.reason.strip()) < 5:
        raise HTTPException(422, "Give a reason (at least 5 characters) - it is written to the audit log")
    if not get_settings().allow_service_restart:
        audit(db, u, "dev.restart_refused", "service", get_settings().service_name, {"reason": body.reason})
        db.commit()
        raise HTTPException(409, "Restart is disabled: set ALLOW_SERVICE_RESTART=true in .env only when the server runs as the installed "
                                 "service (it restarts automatically). Otherwise the server would stop and stay stopped.")
    audit(db, u, "dev.restart", "service", get_settings().service_name, {"reason": body.reason})
    db.commit()
    threading.Timer(1.5, dt.exit_process).start()
    return {"restarting": True, "note": "The server will be unreachable for a short time. The service supervisor starts it again."}
