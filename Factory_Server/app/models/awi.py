"""v2.3 Adaptive Workforce Intelligence: XP ledger, production corrections, anomaly records."""
from datetime import datetime
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.core.db import Base

XP_BUCKETS = ("earned", "pending", "bonus")
XP_KINDS = ("award", "release", "adjustment", "reversal", "bonus")


class XpTransaction(Base):
    """APPEND-ONLY (database trigger). Balance of a bucket = SUM(amount). Nothing is ever edited or deleted:
    a mistake is fixed by a new 'reversal' / 'adjustment' row that carries a reason and an actor."""
    __tablename__ = "xp_transactions"
    __table_args__ = (Index("ix_xpt_user_bucket", "user_id", "bucket"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    bucket: Mapped[str] = mapped_column(String(10))           # earned | pending | bonus
    kind: Mapped[str] = mapped_column(String(15))             # award | release | adjustment | reversal | bonus
    amount: Mapped[int] = mapped_column(Integer)              # signed
    production_log_id: Mapped[int | None] = mapped_column(ForeignKey("production_logs.id"), index=True)
    group_id: Mapped[str | None] = mapped_column(String(36))  # rows that belong to one move (e.g. pending -> earned)
    reason: Mapped[str] = mapped_column(Text, default="")
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    idempotency_key: Mapped[str | None] = mapped_column(String(80), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ProductionCorrection(Base):
    """A request to correct one production entry. The original log is never edited; approval writes a NEW
    production log (negative / positive delta) and an XP reversal row."""
    __tablename__ = "production_corrections"
    __table_args__ = (Index("uq_corr_one_open_per_log", "production_log_id", unique=True,
                            postgresql_where=text("status = 'pending'")),)
    id: Mapped[int] = mapped_column(primary_key=True)
    production_log_id: Mapped[int] = mapped_column(ForeignKey("production_logs.id"), index=True)
    component_process_id: Mapped[int] = mapped_column(ForeignKey("component_processes.id"), index=True)
    requested_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    original_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    original_completed: Mapped[int] = mapped_column(Integer)
    original_rejected: Mapped[int] = mapped_column(Integer)
    corrected_completed: Mapped[int] = mapped_column(Integer)
    corrected_rejected: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(Text)
    error_class: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(12), default="pending")   # pending | approved | rejected
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str] = mapped_column(Text, default="")
    reversal_log_id: Mapped[int | None] = mapped_column(ForeignKey("production_logs.id"))
    xp_delta: Mapped[int] = mapped_column(Integer, default=0)
    material_adjustment_needed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AnomalyRecord(Base):
    """Unusual-update flags. A flag is a question for a human, never a verdict (status: open / reviewed / dismissed)."""
    __tablename__ = "anomaly_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(40), index=True)
    severity: Mapped[str] = mapped_column(String(10), default="info")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    production_log_id: Mapped[int | None] = mapped_column(ForeignKey("production_logs.id"))
    component_process_id: Mapped[int | None] = mapped_column(ForeignKey("component_processes.id"))
    message: Mapped[str] = mapped_column(Text, default="")
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(12), default="open", index=True)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
