"""v3.0 order-level finance. Entries are append-only (a wrong entry is voided with a reason, never edited or deleted).
Nothing is estimated automatically: figures exist only where somebody entered them."""
from datetime import date, datetime
from decimal import Decimal
from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column
from app.core.db import Base

COST_KINDS = ("material", "labour", "machine", "electricity", "outsourced", "transportation", "rework", "other")   # v4.1: + transportation


class OrderFinancial(Base):
    __tablename__ = "order_financials"
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), primary_key=True)
    customer_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    price_note: Mapped[str] = mapped_column(String(200), default="", server_default="")
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OrderCost(Base):
    __tablename__ = "order_costs"
    __table_args__ = (CheckConstraint("amount >= 0", name="ck_order_cost_nonneg"),
                      CheckConstraint("basis in ('actual','estimate')", name="ck_order_cost_basis"))
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    basis: Mapped[str] = mapped_column(String(10))
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    incurred_on: Mapped[date] = mapped_column(Date, server_default=func.current_date())
    note: Mapped[str] = mapped_column(String(300), default="", server_default="")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    voided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    void_reason: Mapped[str] = mapped_column(String(300), default="", server_default="")
