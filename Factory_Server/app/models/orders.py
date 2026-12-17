"""companies, orders, suborders, components, processes, component_processes, workflow history."""
from datetime import date, datetime
from decimal import Decimal
from sqlalchemy import (Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Numeric, String,
                        Text, UniqueConstraint, func)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.db import Base
from app.models.base import TimestampMixin


class Company(Base, TimestampMixin):
    __tablename__ = "companies"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    contact_person: Mapped[str] = mapped_column(String(150), default="")
    contact_details: Mapped[str] = mapped_column(String(255), default="")
    address: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Order(Base, TimestampMixin):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_number: Mapped[str] = mapped_column(String(50), unique=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    received_date: Mapped[date] = mapped_column(Date, server_default=func.current_date())
    expected_delivery: Mapped[date | None] = mapped_column(Date)
    priority: Mapped[int] = mapped_column(Integer, default=4)  # 1 urgent .. 4 low
    category: Mapped[str] = mapped_column(String(80), default="")  # free text, not hard-coded
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="open", index=True)  # open/in_progress/completed/cancelled/removed
    # v2.2 soft removal (only used when the order has production history and cannot be erased)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    removed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    removed_reason: Mapped[str] = mapped_column(Text, default="", server_default="")
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))   # v3.0 Storage Guardian: hidden from default lists, fully searchable/recoverable
    archived_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    previous_status: Mapped[str | None] = mapped_column(String(30))
    original_order_number: Mapped[str | None] = mapped_column(String(50))
    company: Mapped[Company] = relationship(lazy="joined")
    suborders: Mapped[list["Suborder"]] = relationship(back_populates="order", cascade="all, delete-orphan")


class Suborder(Base, TimestampMixin):
    __tablename__ = "suborders"
    id: Mapped[int] = mapped_column(primary_key=True)
    suborder_number: Mapped[str] = mapped_column(String(60), unique=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    delivery_date: Mapped[date | None] = mapped_column(Date)
    priority: Mapped[int] = mapped_column(Integer, default=4)
    description: Mapped[str] = mapped_column(Text, default="")
    # v3.1: customer-facing number of a sub-order whose order was removed (archived); the live number is released for reuse
    original_suborder_number: Mapped[str | None] = mapped_column(String(60))
    order: Mapped[Order] = relationship(back_populates="suborders")
    components: Mapped[list["Component"]] = relationship(back_populates="suborder", cascade="all, delete-orphan")


class Component(Base, TimestampMixin):
    __tablename__ = "components"
    __table_args__ = (
        CheckConstraint("required_qty > 0", name="ck_component_required_pos"),
        CheckConstraint("completed_qty >= 0 AND rejected_qty >= 0 AND rework_qty >= 0", name="ck_component_qty_nonneg"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    suborder_id: Mapped[int] = mapped_column(ForeignKey("suborders.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    drawing_number: Mapped[str] = mapped_column(String(100), default="", index=True)
    pdf_name: Mapped[str] = mapped_column(String(300), default="", server_default="")   # V4.2: drawing PDF named in the Excel "pdf name" column
    material_id: Mapped[int | None] = mapped_column(ForeignKey("materials.id"))
    thickness_mm: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    length_mm: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    width_mm: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    required_qty: Mapped[int] = mapped_column(Integer)
    # v2.1 permanent identification: `id` is the internal Component ID and never changes.
    part_number: Mapped[str] = mapped_column(String(100), default="", server_default="")   # customer part number
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    drawing_revision: Mapped[str] = mapped_column(String(30), default="", server_default="")
    sheet_length_mm: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    sheet_width_mm: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    lifecycle: Mapped[str] = mapped_column(String(12), default="active", server_default="active")  # active/review/cancelled
    lifecycle_reason: Mapped[str] = mapped_column(Text, default="", server_default="")
    # Final-stage aggregates; maintained by production service from the last enabled process.
    completed_qty: Mapped[int] = mapped_column(Integer, default=0)
    rejected_qty: Mapped[int] = mapped_column(Integer, default=0)
    rework_qty: Mapped[int] = mapped_column(Integer, default=0)
    written_off_qty: Mapped[int] = mapped_column(Integer, default=0)  # rejects chosen to be subtracted (not remade)
    delivery_date: Mapped[date | None] = mapped_column(Date)
    priority: Mapped[int] = mapped_column(Integer, default=4)
    # v3.1: bending is decided PER PART. The workflow step is the mechanism; this flag is the requirement it implements
    # (kept in sync by services/workflow.py). bending_source: default | manual | excel | template | migrated
    bending_required: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    bending_source: Mapped[str] = mapped_column(String(12), default="default", server_default="default")
    suborder: Mapped[Suborder] = relationship(back_populates="components")
    material: Mapped["Material"] = relationship(lazy="joined")
    steps: Mapped[list["ComponentProcess"]] = relationship(
        back_populates="component", cascade="all, delete-orphan", order_by="ComponentProcess.sequence")

    @property
    def pending_qty(self) -> int:
        return max(self.required_qty - self.written_off_qty - self.completed_qty, 0)


class Process(Base, TimestampMixin):
    """Manufacturing stage *definition*. Fully data-driven: nothing in code names a stage."""
    __tablename__ = "processes"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    default_sequence: Mapped[int] = mapped_column(Integer, default=0)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    is_optional: Mapped[bool] = mapped_column(Boolean, default=False)  # optional => not in default workflow of new components
    is_default: Mapped[bool] = mapped_column(Boolean, default=True)  # included automatically when a component is created
    requires_machine: Mapped[bool] = mapped_column(Boolean, default=False)
    consumes_material: Mapped[bool] = mapped_column(Boolean, default=False)  # stage that actually consumes sheet stock
    is_final: Mapped[bool] = mapped_column(Boolean, default=False)  # completion here counts toward component completed_qty
    complexity: Mapped[int] = mapped_column(Integer, default=1)  # used by XP formula
    config: Mapped[dict] = mapped_column(JSONB, default=dict)  # process-specific requirements
    workspace: Mapped[str] = mapped_column(String(30), default="", server_default="")  # cad/laser/bender/buffer/packager/transporter (editable)
    std_minutes_per_piece: Mapped[Decimal] = mapped_column(Numeric(8, 2), default=Decimal("1.00"), server_default="1.00")


class ComponentProcess(Base, TimestampMixin):
    """A component's own workflow step (per-component configurable)."""
    __tablename__ = "component_processes"
    __table_args__ = (
        UniqueConstraint("component_id", "process_id", name="uq_component_process"),
        CheckConstraint("completed_qty >= 0 AND rejected_qty >= 0 AND rework_qty >= 0", name="ck_cp_qty_nonneg"),
        Index("ix_cp_status_assignee", "status", "assigned_user_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    component_id: Mapped[int] = mapped_column(ForeignKey("components.id", ondelete="CASCADE"), index=True)
    process_id: Mapped[int] = mapped_column(ForeignKey("processes.id"), index=True)
    sequence: Mapped[int] = mapped_column(Integer)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    required_qty: Mapped[int] = mapped_column(Integer)
    completed_qty: Mapped[int] = mapped_column(Integer, default=0)
    rejected_qty: Mapped[int] = mapped_column(Integer, default=0)
    rework_qty: Mapped[int] = mapped_column(Integer, default=0)
    written_off_qty: Mapped[int] = mapped_column(Integer, default=0)  # rejects chosen to be subtracted (not remade)
    status: Mapped[str] = mapped_column(String(30), default="not_started")
    assigned_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    machine_id: Mapped[int | None] = mapped_column(ForeignKey("machines.id"))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str] = mapped_column(Text, default="")
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str] = mapped_column(Text, default="", server_default="")
    dependency_override_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    # v3.0: why a step is not being worked. required / not_required (never needed for this part) / skipped (was needed,
    # explicitly skipped with a reason). Neither counts as production: quantities, XP and performance only come from logs.
    requirement: Mapped[str] = mapped_column(String(12), default="required", server_default="required")
    skip_reason: Mapped[str] = mapped_column(Text, default="", server_default="")
    skipped_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    skipped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    component: Mapped[Component] = relationship(back_populates="steps")
    process: Mapped[Process] = relationship(lazy="joined")

    @property
    def effective_required(self) -> int:
        """Target for this step = required minus pieces written off (subtract mode) at this or any earlier
        enabled step. Pieces that were scrapped upstream can never arrive here."""
        upstream = sum(s.written_off_qty for s in self.component.steps
                       if s.is_enabled and s.sequence <= self.sequence)
        return max(self.required_qty - upstream, 0)

    @property
    def pending_qty(self) -> int:
        return max(self.effective_required - self.completed_qty, 0)


class WorkflowHistory(Base):
    """Append-only log of every workflow change on a component."""
    __tablename__ = "workflow_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    component_id: Mapped[int] = mapped_column(ForeignKey("components.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(40))  # added/removed/reordered/enabled/disabled/override
    detail: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
