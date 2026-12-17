"""SQLAlchemy engine/session. Every request gets one transactional session."""
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


engine = create_engine(get_settings().database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def _dispatch(events: list[dict]):
    """Push queued realtime events to WebSocket clients (called from a worker thread, after commit)."""
    if not events:
        return
    try:
        import anyio.from_thread
        from app.ws.hub import hub
        anyio.from_thread.run(hub.dispatch, events)
    except Exception:  # realtime is best-effort; DB state is already safely committed
        import logging
        logging.getLogger("tantra.ws").exception("event dispatch failed")


def get_db():
    db = SessionLocal()
    try:
        yield db
        db.commit()
        _dispatch(db.info.pop("events", []))
    except Exception:
        db.rollback()
        db.info.pop("events", None)
        raise
    finally:
        db.close()
