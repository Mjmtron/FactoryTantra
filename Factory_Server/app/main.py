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
from app.api import auth, catalog, dashboard, files, imports, inventory, notifications, orders, production, reports, users
from app.api.auth import limiter
from app.core.config import get_settings
from app.core.db import SessionLocal

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("tantra")


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.services.bootstrap import seed_defaults
    with SessionLocal() as db:
        seed_defaults(db)
        db.commit()
    task = asyncio.create_task(_deadline_loop())
    yield
    task.cancel()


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


app = FastAPI(title=get_settings().app_name, version="1.0.0", lifespan=lifespan)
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
