"""production_logs, machines, maintenance, downtime."""
from datetime import datetime
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func, text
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


class TaskParticipant(Base):
    """v4.1 shared work: who is taking part in a task step. Joining is permanent (no leave / remove): history and XP follow the
    people who actually worked. A row is created by claim, self-join, 'share', or automatically on the first production update."""
    __tablename__ = "task_participants"
    __table_args__ = (UniqueConstraint("component_process_id", "user_id", name="uq_task_participant"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    component_process_id: Mapped[int] = mapped_column(ForeignKey("component_processes.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    joined_via: Mapped[str] = mapped_column(String(24), default="self_join")   # claim|self_join|shared|first_update|admin_assign|backfill_*
    shared_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TaskDepartmentAccess(Base):
    """V4.2: one task (component_process) opened to an extra department. It ADDS eligibility - the process's normal eligibility is
    untouched, so work can never be stranded. Removing sets removed_at; people who already took part stay participants (permanent)."""
    __tablename__ = "task_department_access"
    __table_args__ = (Index("uq_task_dept_access_active", "component_process_id", "department_id", unique=True,
                            postgresql_where=text("removed_at IS NULL")),)
    id: Mapped[int] = mapped_column(primary_key=True)
    component_process_id: Mapped[int] = mapped_column(ForeignKey("component_processes.id", ondelete="CASCADE"), index=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"), index=True)
    reason: Mapped[str] = mapped_column(Text, default="")
    added_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    removed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    removed_reason: Mapped[str] = mapped_column(Text, default="")
