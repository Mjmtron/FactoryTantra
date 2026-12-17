"""materials, inventory categories/items, immutable inventory_transactions, material_reservations."""
from datetime import datetime
from decimal import Decimal
from sqlalchemy import (Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, String, Text,
                        UniqueConstraint, func, text)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.db import Base
from app.models.base import TimestampMixin


class Material(Base, TimestampMixin):
    """Dynamically configurable material types (SS304, MS, custom ...). Density drives weight<->sheet maths."""
    __tablename__ = "materials"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    grade: Mapped[str] = mapped_column(String(50), default="")
    density_g_cm3: Mapped[Decimal] = mapped_column(Numeric(6, 3), default=Decimal("7.850"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # v2.1: a Material row is one MATERIAL + GRADE specification (e.g. family "SS", grade "304").
    family: Mapped[str] = mapped_column(String(50), default="", server_default="")  # SS / MS / Aluminium ... ("" = use name)
    min_thickness_mm: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))  # specification range, NOT stock availability
    max_thickness_mm: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))


class MaterialThickness(Base):
    """Thicknesses actually used/stocked for a material+grade (configurable by owner/admin; must lie in its range)."""
    __tablename__ = "material_thicknesses"
    __table_args__ = (UniqueConstraint("material_id", "thickness_mm", name="uq_material_thickness"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="CASCADE"), index=True)
    thickness_mm: Mapped[Decimal] = mapped_column(Numeric(6, 2))


class SheetSize(Base):
    """Named sheet sizes. Dimensions are always stored in millimetres (4x8 ft = 1219.2 x 2438.4 mm)."""
    __tablename__ = "sheet_sizes"
    __table_args__ = (UniqueConstraint("length_mm", "width_mm", name="uq_sheet_size_dims"),
                      CheckConstraint("length_mm > 0 and width_mm > 0", name="ck_sheet_size_pos"))
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)
    length_mm: Mapped[Decimal] = mapped_column(Numeric(10, 2))  # long side
    width_mm: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    is_standard: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class InventoryCategory(Base):
    __tablename__ = "inventory_categories"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)  # Sheets, Consumables, Gas, ... + custom
    tracks_sheets: Mapped[bool] = mapped_column(Boolean, default=False)


class InventoryItem(Base, TimestampMixin):
    """Current stock snapshot. Columns are ONLY changed by services.inventory.post_transaction()
    in the same DB transaction that inserts an InventoryTransaction row."""
    __tablename__ = "inventory_items"
    __table_args__ = (
        CheckConstraint("quantity >= 0", name="ck_inv_qty_nonneg"),
        CheckConstraint("weight_kg >= 0", name="ck_inv_weight_nonneg"),
        CheckConstraint("reserved_quantity >= 0", name="ck_inv_reserved_nonneg"),
        CheckConstraint("reserved_quantity <= quantity", name="ck_inv_reserved_le_qty"),
        CheckConstraint("unit_price IS NULL OR unit_price >= 0", name="ck_inv_price_nonneg"),
        UniqueConstraint("category_id", "name", "material_id", "thickness_mm", "length_mm", "width_mm",
                         "storage_location", name="uq_inventory_identity", postgresql_nulls_not_distinct=True),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("inventory_categories.id"))
    name: Mapped[str] = mapped_column(String(150))
    material_id: Mapped[int | None] = mapped_column(ForeignKey("materials.id"), index=True)
    thickness_mm: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    length_mm: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    width_mm: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), default=0)  # sheets, or units for non-sheet items
    weight_kg: Mapped[Decimal] = mapped_column(Numeric(14, 3), default=0)
    reserved_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), default=0)
    unit: Mapped[str] = mapped_column(String(20), default="sheet")
    storage_location: Mapped[str] = mapped_column(String(100), default="")
    min_stock: Mapped[Decimal] = mapped_column(Numeric(14, 3), default=0)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))  # v2.2 removed from stock lists
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))        # V4.2 stock valuation: price per stock unit (finance only, never in item_out)
    unit_price_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    unit_price_updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    category: Mapped[InventoryCategory] = relationship(lazy="joined")
    material: Mapped[Material] = relationship(lazy="joined")

    @property
    def available_quantity(self) -> Decimal:
        return self.quantity - self.reserved_quantity


class InventoryTransaction(Base):
    """IMMUTABLE ledger. A Postgres trigger (see migration) rejects UPDATE and DELETE."""
    __tablename__ = "inventory_transactions"
    __table_args__ = (Index("ix_invtx_item_time", "item_id", "created_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("inventory_items.id"), index=True)
    kind: Mapped[str] = mapped_column(String(30))  # add/remove/reserve/release/damage/scrap/consume/transfer_in/transfer_out
    qty_delta: Mapped[Decimal] = mapped_column(Numeric(14, 3), default=0)
    weight_delta_kg: Mapped[Decimal] = mapped_column(Numeric(14, 3), default=0)
    reserved_delta: Mapped[Decimal] = mapped_column(Numeric(14, 3), default=0)
    qty_after: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    weight_after_kg: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    reserved_after: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reference_type: Mapped[str] = mapped_column(String(40), default="")  # order/component/manual/transfer
    reference_id: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(Text, default="")
    client_op_id: Mapped[str | None] = mapped_column(String(64), unique=True)  # offline-queue idempotency key
    # v2.1 traceability (all optional): who/where/why the material moved
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), index=True)
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)  # who received/used the material
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), index=True)
    component_id: Mapped[int | None] = mapped_column(ForeignKey("components.id"), index=True)
    purpose: Mapped[str] = mapped_column(Text, default="", server_default="")
    supplier: Mapped[str] = mapped_column(String(150), default="", server_default="")
    purchase_reference: Mapped[str] = mapped_column(String(100), default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MaterialReservation(Base, TimestampMixin):
    __tablename__ = "material_reservations"
    __table_args__ = (CheckConstraint("quantity > 0", name="ck_resv_qty_pos"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("inventory_items.id"), index=True)
    component_id: Mapped[int] = mapped_column(ForeignKey("components.id", ondelete="CASCADE"), index=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    consumed: Mapped[Decimal] = mapped_column(Numeric(14, 3), default=0)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active/released/consumed
