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
from app.api import orderflow, auth, awi, drawings, workspaces, storage, owner, performance, skills, catalog, dashboard, employees, excel, files, insights, templates, imports, inventory, jobtitles, maintenance, notifications, orders, production, reports, sheets, users
from app.api.auth import limiter
from app.core.config import get_settings
from app.core.db import SessionLocal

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


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.services.bootstrap import seed_defaults
    from sqlalchemy.exc import OperationalError, ProgrammingError
    try:
        with SessionLocal() as db:
            seed_defaults(db)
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
            await asyncio.sleep(3600)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("retention clean-up failed")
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
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("drawing scan failed")
        await asyncio.sleep(minutes * 60)


async def _deadline_loop():
    """Hourly: notify about approaching/missed deadlines. Failure here must never crash the server."""
    from app.services.deadlines import deadline_scan
    while True:
        try:
            await asyncio.sleep(3600)
            await asyncio.to_thread(deadline_scan)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("deadline scan failed")


app = FastAPI(title=get_settings().app_name, version="3.1.1", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins.split(","),
                   allow_methods=["*"], allow_headers=["*"])


OWNER_CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
             "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    if request.url.path.startswith("/owner-console"):
        resp.headers["Content-Security-Policy"] = OWNER_CSP
        resp.headers["Cache-Control"] = "no-store"
    if request.url.scheme == "https":
        resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return resp


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse({"detail": "Internal server error"}, status_code=500)


@app.get("/health", tags=["system"])
def health():
    from sqlalchemy import text
    with SessionLocal() as db:
        db.execute(text("select 1"))
    return {"status": "ok", "app": get_settings().app_name}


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


# v3.0 desktop Owner/Admin console (static, no build step, no CDN): served by the same server, same database.
from pathlib import Path as _Path
from fastapi.staticfiles import StaticFiles
_console = _Path(__file__).parent / "web" / "owner"
if _console.is_dir():
    app.mount("/owner-console", StaticFiles(directory=str(_console), html=True), name="owner-console")
