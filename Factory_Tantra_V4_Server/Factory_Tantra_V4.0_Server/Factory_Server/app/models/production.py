"""production_logs, machines, maintenance, downtime."""
from datetime import datetime
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.db import Base
from app.models.base import TimestampMixin


class Machine(Base, TimestampMixin):
    __tablename__ = "machines"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    category: Mapped[str] = mapped_column(String(80), default="")
    status: Mapped[str] = mapped_column(String(20), default="operational")  # operational/faulty/maintenance/idle
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))  # v2.2 retired machines are hidden


class MachineMaintenance(Base):
    __tablename__ = "machine_maintenance"
    id: Mapped[int] = mapped_column(primary_key=True)
    machine_id: Mapped[int] = mapped_column(ForeignKey("machines.id", ondelete="CASCADE"), index=True)
    performed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    description: Mapped[str] = mapped_column(Text, default="")
    performed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class MachineDowntime(Base):
    __tablename__ = "machine_downtime"
    id: Mapped[int] = mapped_column(primary_key=True)
    machine_id: Mapped[int] = mapped_column(ForeignKey("machines.id", ondelete="CASCADE"), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(Text, default="")
    reported_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class ProductionLog(Base):
    """Append-only record of every production update (who, when, how many)."""
    __tablename__ = "production_logs"
    __table_args__ = (Index("ix_plog_cp_time", "component_process_id", "created_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    component_process_id: Mapped[int] = mapped_column(ForeignKey("component_processes.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    machine_id: Mapped[int | None] = mapped_column(ForeignKey("machines.id"))
    completed_delta: Mapped[int] = mapped_column(Integer, default=0)
    rejected_delta: Mapped[int] = mapped_column(Integer, default=0)
    rework_delta: Mapped[int] = mapped_column(Integer, default=0)
    rejection_mode: Mapped[str] = mapped_column(String(20), default="")  # "subtract" | "remake" (see services/production)
    status_after: Mapped[str] = mapped_column(String(30), default="")
    xp_awarded: Mapped[int] = mapped_column(Integer, default=0)
    note: Mapped[str] = mapped_column(Text, default="")
    override_overproduction: Mapped[bool] = mapped_column(Boolean, default=False)
    client_op_id: Mapped[str | None] = mapped_column(String(64), unique=True)  # dedupes offline replays
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
