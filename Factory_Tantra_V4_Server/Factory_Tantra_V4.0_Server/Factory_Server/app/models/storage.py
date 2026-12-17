"""v3.0 Storage Guardian: cleanup run records and periodic size snapshots (growth rate)."""
from datetime import datetime
from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.core.db import Base


class CleanupRun(Base):
    __tablename__ = "cleanup_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    dry_run: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    triggered_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    report: Mapped[dict] = mapped_column(JSONB, default=dict)
    warnings: Mapped[list] = mapped_column(JSONB, default=list)
    bytes_freed: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")


class StorageSnapshot(Base):
    __tablename__ = "storage_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    taken_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    total_bytes: Mapped[int] = mapped_column(BigInteger)
    detail: Mapped[dict] = mapped_column(JSONB, default=dict)
