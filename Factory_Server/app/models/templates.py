"""Reusable manufacturing process templates. A template is COPIED into a component's own steps when the component is
created; editing a template later never touches existing components or their production history."""
from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.core.db import Base


class ProcessTemplate(Base):
    __tablename__ = "process_templates"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")


class ProcessTemplateStep(Base):
    __tablename__ = "process_template_steps"
    __table_args__ = (UniqueConstraint("template_id", "process_id", name="uq_template_process"),
                      UniqueConstraint("template_id", "sequence", name="uq_template_sequence"))
    id: Mapped[int] = mapped_column(primary_key=True)
    template_id: Mapped[int] = mapped_column(ForeignKey("process_templates.id", ondelete="CASCADE"), index=True)
    process_id: Mapped[int] = mapped_column(ForeignKey("processes.id"))
    sequence: Mapped[int] = mapped_column(Integer)
