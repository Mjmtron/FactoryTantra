"""Factory Tantra server entry point."""
import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from app.api import developer, help as help_api, orderflow, auth, awi, drawings, workspaces, storage, owner, performance, skills, catalog, dashboard, employees, excel, files, insights, templates, imports, inventory, jobtitles, maintenance, notifications, orders, production, reports, sheets, users, team
from app.api.auth import limiter
from app.api.developer import public
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.version import APP_VERSION

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def _file_logging():
    """Rotating server log in storage/logs (old rotated files are removed by the Storage Guardian after 30 days)."""
    try:
        from logging.handlers import RotatingFileHandler
        from pathlib import Path
        d = Path(get_settings().storage_dir) / "logs"
        d.mkdir(parents=True, exist_ok=True)
        h = RotatingFileHandler(d / "tantra.log", maxBytes=5_000_000, backupCount=5, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        logging.getLogger().addHandler(h)
    except OSError:
        pass


_file_logging()
log = logging.getLogger("tantra")
from app.services import devtools as _dt


def _record_install_version(db) -> None:
    """Remember which release is installed and when it changed (shown in Developer > Versions)."""
    from datetime import datetime, timezone
    from app.services.settings import get_setting, set_setting
    now = datetime.now(timezone.utc).isoformat()
    cur = get_setting(db, "install.version", "")
    if not get_setting(db, "install.first_seen_at", ""):
        set_setting(db, "install.first_seen_at", now)
    if cur != APP_VERSION:
        if cur:
            set_setting(db, "install.previous_version", cur)
            set_setting(db, "install.upgraded_at", now)
        set_setting(db, "install.version", APP_VERSION)


@asynccontextmanager
async def lifespan(app: FastAPI):
    import os
    from app.core.config import check_secret_key
    check_secret_key(get_settings().secret_key, os.environ.get("TANTRA_ALLOW_INSECURE_SECRET") == "1")
    from app.services.bootstrap import seed_defaults
    from sqlalchemy.exc import OperationalError, ProgrammingError
    try:
        with SessionLocal() as db:
            seed_defaults(db)
            _record_install_version(db)
            db.commit()
    except OperationalError as e:
        raise RuntimeError("Cannot reach PostgreSQL with the DATABASE_URL in .env (is PostgreSQL running, are the user, password and "
                           "database right?). Run:  python run_server.py --check   for a diagnosis.  Details: " + str(e.orig)[:200]) from None
    except ProgrammingError as e:
        raise RuntimeError("The database tables are missing or out of date. Run:  python run_server.py   (it applies the migrations "
                           "for you), or:  alembic upgrade head.  Details: " + str(e.orig)[:200]) from None
    task = asyncio.create_task(_deadline_loop())
    cleanup = asyncio.create_task(_retention_loop())
    vault = asyncio.create_task(_drawing_scan_loop())
    yield
    task.cancel()
    cleanup.cancel()
    vault.cancel()


async def _retention_loop():
    """Weekly clean-up (first check 2 minutes after start-up, then hourly; it only runs when a week has passed)."""
    from app.services.storage_guardian import scheduled_tick
    await asyncio.sleep(120)
    while True:
        try:
            await asyncio.to_thread(scheduled_tick)
            _dt.task_mark("retention", True, interval_s=3600)
            await asyncio.sleep(3600)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.exception("retention clean-up failed")
            _dt.task_mark("retention", False, f"{type(e).__name__}: {e}", interval_s=3600)
            _dt.record_error("worker", e, message="Retention clean-up failed")
            await asyncio.sleep(3600)


def _drawing_scan_once():
    from app.services.drawings import scan_all
    with SessionLocal() as db:
        scan_all(db)
        db.commit()


async def _drawing_scan_loop():
    """Re-index registered drawing folders on a timer (first run 60 s after start-up, so it also resumes after a restart).
    Failure here must never crash the server; an unreachable folder marks nothing as missing."""
    minutes = get_settings().drawing_scan_minutes
    if minutes <= 0:
        return
    await asyncio.sleep(60)
    while True:
        try:
            await asyncio.to_thread(_drawing_scan_once)
            _dt.task_mark("drawing_scan", True, interval_s=minutes * 60)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.exception("drawing scan failed")
            _dt.task_mark("drawing_scan", False, f"{type(e).__name__}: {e}", interval_s=minutes * 60)
            _dt.record_error("drawing_scan", e, message="Background drawing scan failed")
        await asyncio.sleep(minutes * 60)


async def _deadline_loop():
    """Hourly: notify about approaching/missed deadlines. Failure here must never crash the server."""
    from app.services.deadlines import deadline_scan
    while True:
        try:
            await asyncio.sleep(3600)
            await asyncio.to_thread(deadline_scan)
            _dt.task_mark("deadline_scan", True, interval_s=3600)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.exception("deadline scan failed")
            _dt.task_mark("deadline_scan", False, f"{type(e).__name__}: {e}", interval_s=3600)
            _dt.record_error("worker", e, message="Deadline scan failed")


# V4.0 desktop app: same-origin only. blob: is needed for the authenticated PDF preview (the PDF is fetched with the login token, then shown from memory).
DESKTOP_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; "
               "connect-src 'self'; frame-src 'self' blob:; object-src blob:; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
_docs = get_settings().enable_api_docs
app = FastAPI(title=get_settings().app_name, version=APP_VERSION, lifespan=lifespan,
              docs_url="/docs" if _docs else None, redoc_url="/redoc" if _docs else None, openapi_url="/openapi.json" if _docs else None)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins.split(","),
                   allow_methods=["*"], allow_headers=["*"])


OWNER_CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
             "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


@app.middleware("http")
async def request_context(request: Request, call_next):
    """V4.0: correlation ID on every request/response, client version tracking, and 5xx capture for the Error Centre."""
    import uuid
    rid = uuid.uuid4().hex[:12]
    request.state.request_id = rid
    _dt.note_client(request.headers.get("x-client-platform", "").lower(), request.headers.get("x-client-version", ""))
    resp = await call_next(request)
    resp.headers["X-Request-ID"] = rid
    if resp.status_code >= 500 and not getattr(request.state, "error_recorded", False):
        _dt.record_error(_dt.classify(None, request.url.path), message=f"HTTP {resp.status_code}", request_id=rid,
                         method=request.method, path=request.url.path, status_code=resp.status_code)
    return resp


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    if request.url.path.startswith("/owner-console"):
        resp.headers["Content-Security-Policy"] = OWNER_CSP
        resp.headers["Cache-Control"] = "no-store"
    elif request.url.path.startswith("/desktop"):
        resp.headers["Content-Security-Policy"] = DESKTOP_CSP
        if not request.url.path.startswith("/desktop/assets/"):
            resp.headers["Cache-Control"] = "no-store"
    if request.url.scheme == "https":
        resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return resp


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    rid = getattr(request.state, "request_id", "")
    log.exception("Unhandled error on %s %s [%s]", request.method, request.url.path, rid)
    request.state.error_recorded = True
    _dt.record_error(_dt.classify(exc, request.url.path), exc, request_id=rid, method=request.method,
                     path=request.url.path, status_code=500)
    return JSONResponse({"detail": "Internal server error", "request_id": rid}, status_code=500, headers={"X-Request-ID": rid})


@app.get("/health", tags=["system"])
def health():
    from sqlalchemy import text
    with SessionLocal() as db:
        db.execute(text("select 1"))
    return {"status": "ok", "app": get_settings().app_name}


app.include_router(public)
app.include_router(developer.router)
app.include_router(help_api.router)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(catalog.router)
app.include_router(inventory.router)
app.include_router(orderflow.router)   # before orders: /orders/board must win over /orders/{id}
app.include_router(orders.router)
app.include_router(production.router)
app.include_router(notifications.router)
app.include_router(dashboard.router)
app.include_router(files.router)
app.include_router(imports.router)
app.include_router(reports.router)
app.include_router(jobtitles.router)
app.include_router(employees.router)
app.include_router(sheets.router)
app.include_router(excel.router)
app.include_router(excel.bulk)
app.include_router(templates.router)
app.include_router(insights.router)
app.include_router(maintenance.router)
app.include_router(awi.router)
app.include_router(skills.router)
app.include_router(performance.router)
app.include_router(drawings.router)
app.include_router(workspaces.router)
app.include_router(storage.router)
app.include_router(owner.router)
app.include_router(team.router)


# v3.0 desktop Owner/Admin console (static, no build step, no CDN): served by the same server, same database.
from pathlib import Path as _Path
from fastapi.staticfiles import StaticFiles
_console = _Path(__file__).parent / "web" / "owner"
if _console.is_dir():
    app.mount("/owner-console", StaticFiles(directory=str(_console), html=True), name="owner-console")

# ---- V4.0 desktop application (React build, served by FastAPI at /desktop/) ------------------------------------
_desktop = _Path(__file__).parent / "web" / "desktop"
if (_desktop / "index.html").exists():
    from fastapi.responses import FileResponse, RedirectResponse

    @app.get("/desktop", include_in_schema=False)
    def _desktop_root():
        return RedirectResponse("/desktop/")

    app.mount("/desktop/assets", StaticFiles(directory=str(_desktop / "assets")), name="desktop-assets")

    @app.get("/desktop/{path:path}", include_in_schema=False)
    def _desktop_spa(path: str):
        """Single-page app: real files (favicon, version.json) are served as they are, every other path gets index.html (client-side routing)."""
        f = (_desktop / path).resolve()
        if path and f.is_file() and _desktop.resolve() in f.parents:
            return FileResponse(f)
        return FileResponse(_desktop / "index.html")
