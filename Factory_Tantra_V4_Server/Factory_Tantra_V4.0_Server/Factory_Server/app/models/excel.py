"""Excel synchronisation: import sessions (the stored original + what was detected/approved) and component revisions."""
from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.core.db import Base


class ExcelImportSession(Base):
    """One uploaded file. status: previewed -> applied | rejected (| failed). Nothing touches orders until applied."""
    __tablename__ = "excel_import_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(255))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    stored_path: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="previewed", index=True)
    order_number: Mapped[str] = mapped_column(String(60), default="", index=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), index=True)
    revision_no: Mapped[int | None] = mapped_column(Integer)          # assigned when applied (1, 2, 3 ... per order)
    mapping: Mapped[dict] = mapped_column(JSONB, default=dict)
    options: Mapped[dict] = mapped_column(JSONB, default=dict)
    rows: Mapped[list] = mapped_column(JSONB, default=list)            # normalised rows, kept for revision comparison
    summary: Mapped[dict] = mapped_column(JSONB, default=dict)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str] = mapped_column(Text, default="")


class ExcelImportChange(Base):
    """One detected result per Excel row / per missing component. `resolution` holds the admin's decision."""
    __tablename__ = "excel_import_changes"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("excel_import_sessions.id", ondelete="CASCADE"), index=True)
    row_no: Mapped[int | None] = mapped_column(Integer)
    category: Mapped[str] = mapped_column(String(20))   # new/updated/unchanged/missing/duplicate/ambiguous/error
    component_id: Mapped[int | None] = mapped_column(ForeignKey("components.id", ondelete="SET NULL"))
    part_number: Mapped[str] = mapped_column(String(100), default="")
    name: Mapped[str] = mapped_column(String(200), default="")
    data: Mapped[dict] = mapped_column(JSONB, default=dict)      # the normalised Excel values for this row
    diffs: Mapped[dict] = mapped_column(JSONB, default=dict)     # {field: {"old": .., "new": ..}}
    warnings: Mapped[list] = mapped_column(JSONB, default=list)
    errors: Mapped[list] = mapped_column(JSONB, default=list)
    needs_decision: Mapped[bool] = mapped_column(default=False)
    options: Mapped[list] = mapped_column(JSONB, default=list)   # resolutions the admin may choose for this row
    resolution: Mapped[str] = mapped_column(String(20), default="pending")
    resolution_reason: Mapped[str] = mapped_column(Text, default="")
    target_suborder_id: Mapped[int | None] = mapped_column(Integer)
    link_component_id: Mapped[int | None] = mapped_column(Integer)


class ComponentRevision(Base):
    """Old specification of a component, stored every time an Excel sync / bulk edit changes it."""
    __tablename__ = "component_revisions"
    id: Mapped[int] = mapped_column(primary_key=True)
    component_id: Mapped[int] = mapped_column(ForeignKey("components.id", ondelete="CASCADE"), index=True)
    revision_no: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(20))    # excel / bulk_edit
    session_id: Mapped[int | None] = mapped_column(ForeignKey("excel_import_sessions.id", ondelete="SET NULL"))
    changed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    snapshot: Mapped[dict] = mapped_column(JSONB, default=dict)   # values BEFORE the change
    changes: Mapped[dict] = mapped_column(JSONB, default=dict)    # {field: {"old","new"}}
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
