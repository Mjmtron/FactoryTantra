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
from app.api import auth, awi, performance, skills, catalog, dashboard, employees, excel, files, insights, templates, imports, inventory, jobtitles, maintenance, notifications, orders, production, reports, sheets, users
from app.api.auth import limiter
from app.core.config import get_settings
from app.core.db import SessionLocal

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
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
    yield
    task.cancel()
    cleanup.cancel()


async def _retention_loop():
    """Weekly clean-up (first check 2 minutes after start-up, then hourly; it only runs when a week has passed)."""
    from app.services.retention import run_if_due
    await asyncio.sleep(120)
    while True:
        try:
            await asyncio.to_thread(run_if_due)
            await asyncio.sleep(3600)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("retention clean-up failed")
            await asyncio.sleep(3600)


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


app = FastAPI(title=get_settings().app_name, version="2.3.0", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins.split(","),
                   allow_methods=["*"], allow_headers=["*"])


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
