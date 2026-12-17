"""v3.0 Drawing Vault: indexed PDF drawings found in administrator-selected folders, and their links to components.
Original PDF files are only ever read. Rows are never deleted: a changed / moved / vanished file changes status."""
from datetime import datetime
from sqlalchemy import BigInteger, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.core.db import Base


class DrawingFolder(Base):
    __tablename__ = "drawing_folders"
    id: Mapped[int] = mapped_column(primary_key=True)
    path: Mapped[str] = mapped_column(String(1000), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_scan_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_scan_error: Mapped[str] = mapped_column(Text, default="", server_default="")
    # v3.1: human label, optional link to one order, normalised comparison key, last accessibility check
    label: Mapped[str] = mapped_column(String(200), default="", server_default="")
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id", ondelete="SET NULL"), index=True)
    path_key: Mapped[str] = mapped_column(String(1000), default="", server_default="", index=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verify_state: Mapped[str] = mapped_column(String(20), default="", server_default="")   # ok|missing|unreadable|unavailable|empty


class DrawingFile(Base):
    __tablename__ = "drawing_files"
    __table_args__ = (
        Index("uq_drawing_active_path", "folder_id", "rel_path", unique=True,
              postgresql_where=text("status in ('active','missing')")),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    folder_id: Mapped[int] = mapped_column(ForeignKey("drawing_folders.id"), index=True)
    rel_path: Mapped[str] = mapped_column(String(1000))          # relative to the folder; never sent to non-admins
    filename: Mapped[str] = mapped_column(String(300), index=True)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    mtime_ns: Mapped[int] = mapped_column(BigInteger)
    page_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(12), default="active", server_default="active", index=True)  # active/missing/replaced
    text_excerpt: Mapped[str] = mapped_column(Text, default="", server_default="")
    has_text: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    drawing_number: Mapped[str] = mapped_column(String(100), default="", server_default="", index=True)
    revision: Mapped[str] = mapped_column(String(30), default="", server_default="")
    meta: Mapped[dict] = mapped_column(JSONB, default=dict)      # guessed material / thickness / customer hints, extraction notes
    meta_confidence: Mapped[float] = mapped_column(Float, default=0.0, server_default="0")
    meta_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    confirmed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    duplicate_of_id: Mapped[int | None] = mapped_column(ForeignKey("drawing_files.id"))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    missing_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    replaced_by_id: Mapped[int | None] = mapped_column(ForeignKey("drawing_files.id"))


class ComponentDrawing(Base):
    """Explicit, admin-confirmed link component -> drawing file. History is kept: a replaced link stays as a
    superseded row so completed production can still be traced to the revision that was current at the time."""
    __tablename__ = "component_drawings"
    __table_args__ = (
        Index("uq_component_active_drawing", "component_id", unique=True, postgresql_where=text("is_active")),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    component_id: Mapped[int] = mapped_column(ForeignKey("components.id", ondelete="CASCADE"), index=True)
    drawing_file_id: Mapped[int] = mapped_column(ForeignKey("drawing_files.id"), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    linked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    linked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    superseded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(Text, default="", server_default="")
    review_note: Mapped[str] = mapped_column(Text, default="", server_default="")   # e.g. "file changed on disk - approve new version"


class DrawingAlias(Base):
    """V4.0 administrator-managed alias: a folder/company/product/variant spelling that means the same thing as a canonical name."""
    __tablename__ = "drawing_aliases"
    __table_args__ = (UniqueConstraint("kind", "alias_key", name="uq_drawing_alias_kind_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(10))          # company | product | variant
    alias: Mapped[str] = mapped_column(String(300))
    alias_key: Mapped[str] = mapped_column(String(300))
    canonical: Mapped[str] = mapped_column(String(300))
    canonical_key: Mapped[str] = mapped_column(String(300), index=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OrderDrawingFolder(Base):
    """V4.2: which drawing folder(s) hold the PDFs of an order. Folder = <root>/<company>/<variant>; an order may use several folders and a
    folder may serve several orders. Detaching only removes this link: the folder, its indexed files and existing drawing links stay."""
    __tablename__ = "order_drawing_folders"
    __table_args__ = (UniqueConstraint("order_id", "folder_id", "subpath", name="uq_order_drawing_folder"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    folder_id: Mapped[int] = mapped_column(ForeignKey("drawing_folders.id", ondelete="CASCADE"), index=True)
    subpath: Mapped[str] = mapped_column(String(1000), default="", server_default="")   # "" = the whole registered folder; else a sub-folder of it
    linked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    linked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
