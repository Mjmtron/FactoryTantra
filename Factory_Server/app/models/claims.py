"""v4.3 upcoming-order claims: an employee reserves a STAGE of a whole ORDER (never individual parts) before it becomes ready."""
from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, func, text
from sqlalchemy.orm import Mapped, mapped_column
from app.core.db import Base

__all__ = ["OrderClaim"]


class OrderClaim(Base):
    __tablename__ = "order_claims"
    __table_args__ = (Index("uq_order_claim_active", "order_id", "process_id", "user_id", unique=True,
                            postgresql_where=text("status = 'active'")),)
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    process_id: Mapped[int] = mapped_column(ForeignKey("processes.id", ondelete="RESTRICT"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    status: Mapped[str] = mapped_column(String(12), default="active", server_default="active")   # active | released
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), server_default=func.now())
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    released_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
