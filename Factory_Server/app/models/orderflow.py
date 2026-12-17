"""v3.1 order-level workflow records: order events (timeline), order-based XP awards, QR part labels, inspections."""
from datetime import datetime
from decimal import Decimal
from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.core.db import Base


class OrderEvent(Base):
    """One readable line of an order's history. A whole-order update is ONE row (with counts); the per-part production
    history stays in production_logs. event_key (unique when set) makes an event idempotent."""
    __tablename__ = "order_events"
    __table_args__ = (Index("ix_order_events_order_created", "order_id", "created_at"),
                      Index("uq_order_events_key", "event_key", unique=True, postgresql_where=text("event_key IS NOT NULL")))
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"))
    process_id: Mapped[int | None] = mapped_column(ForeignKey("processes.id"))
    component_id: Mapped[int | None] = mapped_column(ForeignKey("components.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(30))   # stage_started|stage_update|stage_completed|handover|xp_awarded|inspection|issue
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    whole_order: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    summary: Mapped[dict] = mapped_column(JSONB, default=dict)
    remarks: Mapped[str] = mapped_column(Text, default="", server_default="")
    event_key: Mapped[str | None] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OrderXpAward(Base):
    """Audit of one order-stage XP milestone per contributor (the money is in xp_transactions; this says why)."""
    __tablename__ = "order_xp_awards"
    __table_args__ = (UniqueConstraint("order_id", "process_id", "user_id", name="uq_order_xp_once"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"))
    process_id: Mapped[int] = mapped_column(ForeignKey("processes.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    share_pct: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    pieces: Mapped[int] = mapped_column(Integer, default=0)
    parts: Mapped[int] = mapped_column(Integer, default=0)
    xp: Mapped[int] = mapped_column(Integer)
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PartLabel(Base):
    """Stable, unguessable QR identity of ONE part of ONE order. Quantity never multiplies labels."""
    __tablename__ = "part_labels"
    __table_args__ = (UniqueConstraint("component_id", name="uq_part_label_component"),
                      UniqueConstraint("token", name="uq_part_label_token"), Index("ix_part_labels_order", "order_id"))
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"))
    component_id: Mapped[int] = mapped_column(ForeignKey("components.id", ondelete="CASCADE"))
    token: Mapped[str] = mapped_column(String(32))
    alias_of_id: Mapped[int | None] = mapped_column(ForeignKey("part_labels.id", ondelete="SET NULL"))   # confirmed merge of duplicate drawing rows
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    print_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_printed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Inspection(Base):
    """APPEND-ONLY (trigger blocks UPDATE). A new inspection is a new row; the latest one is the current status."""
    __tablename__ = "inspections"
    __table_args__ = (CheckConstraint("result in ('passed','failed','rework_required')", name="ck_inspection_result"),
                      Index("ix_inspections_component", "component_id", "id"))
    id: Mapped[int] = mapped_column(primary_key=True)
    component_id: Mapped[int] = mapped_column(ForeignKey("components.id", ondelete="CASCADE"))
    result: Mapped[str] = mapped_column(String(20))
    inspector_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    remarks: Mapped[str] = mapped_column(Text, default="", server_default="")
    rework_instructions: Mapped[str] = mapped_column(Text, default="", server_default="")
    quantity_checked: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class XpDeferred(Base):
    """v4.1: XP earned but above the employee's daily cap. It is NOT lost: it is paid out on later days (oldest first) as cap frees up."""
    __tablename__ = "xp_deferred"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"))
    process_id: Mapped[int] = mapped_column(ForeignKey("processes.id"))
    amount: Mapped[int] = mapped_column(Integer)                 # total earned above the cap
    released_amount: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
