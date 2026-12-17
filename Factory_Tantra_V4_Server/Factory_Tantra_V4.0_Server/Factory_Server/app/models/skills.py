"""v2.3 skills: per-employee per-process skill profile, assessments, training, task contributions, assignment overrides."""
from datetime import datetime
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column
from app.core.db import Base


class ProcessSkillRequirement(Base):
    """Optional per-process skill gate. No row = no gate (V2.2 behaviour). restricted = only people at or above
    min_rating may be given the task without a recorded manager override."""
    __tablename__ = "process_skill_requirements"
    process_id: Mapped[int] = mapped_column(ForeignKey("processes.id", ondelete="CASCADE"), primary_key=True)
    min_rating: Mapped[int] = mapped_column(Integer, default=0)
    restricted: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SkillProfile(Base):
    __tablename__ = "skill_profiles"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    process_id: Mapped[int] = mapped_column(ForeignKey("processes.id", ondelete="CASCADE"), primary_key=True)
    rating: Mapped[float] = mapped_column(Float, default=0.0)         # 0..100
    quality_ema: Mapped[float | None] = mapped_column(Float)          # recent first-pass quality 0..1
    samples: Mapped[int] = mapped_column(Integer, default=0)          # production updates that fed the rating
    last_assessed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_activity_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SkillAssessment(Base):
    """Append-only record of every practical / supervisor assessment."""
    __tablename__ = "skill_assessments"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    process_id: Mapped[int] = mapped_column(ForeignKey("processes.id"))
    assessor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    score: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(20))                     # practical | supervisor
    rating_before: Mapped[float] = mapped_column(Float, default=0.0)
    rating_after: Mapped[float] = mapped_column(Float, default=0.0)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TrainingRecord(Base):
    __tablename__ = "training_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    process_id: Mapped[int | None] = mapped_column(ForeignKey("processes.id"))
    title: Mapped[str] = mapped_column(String(200))
    trainer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(12), default="planned")   # planned | completed
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    note: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TaskContribution(Base):
    """Manager-set split of one shared task. Shares of ACTIVE rows sum to 100; replaced plans become 'superseded'."""
    __tablename__ = "task_contributions"
    __table_args__ = (Index("uq_contrib_active", "component_process_id", "user_id", unique=True,
                            postgresql_where=text("status = 'active'")),)
    id: Mapped[int] = mapped_column(primary_key=True)
    component_process_id: Mapped[int] = mapped_column(ForeignKey("component_processes.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    share_pct: Mapped[int] = mapped_column(Integer)
    role: Mapped[str] = mapped_column(String(60), default="")
    status: Mapped[str] = mapped_column(String(12), default="active")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AssignmentOverride(Base):
    """A manager gave a task to someone below the skill requirement. Always has a reason."""
    __tablename__ = "assignment_overrides"
    id: Mapped[int] = mapped_column(primary_key=True)
    component_process_id: Mapped[int] = mapped_column(ForeignKey("component_processes.id"), index=True)
    assignee_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    manager_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    assignee_rating: Mapped[float] = mapped_column(Float, default=0.0)
    required_rating: Mapped[int] = mapped_column(Integer, default=0)
    restricted: Mapped[bool] = mapped_column(Boolean, default=False)
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
