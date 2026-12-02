from datetime import datetime

from sqlalchemy import JSON, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.db.base import Base


class KnowledgeNodeORM(Base):
    """Единица знаний: тема/навык, по которой движок считает mastery."""

    __tablename__ = "knowledge_nodes"
    __table_args__ = (UniqueConstraint("code", name="uq_knowledge_nodes_code"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(120), index=True)
    title: Mapped[str] = mapped_column(String(200))
    skill: Mapped[str] = mapped_column(String(40), index=True)
    level: Mapped[str] = mapped_column(String(4), index=True)
    topic: Mapped[str] = mapped_column(String(120), index=True)
    description: Mapped[str | None] = mapped_column(Text)
    parent_code: Mapped[str | None] = mapped_column(String(120), index=True)
    prerequisites: Mapped[list[str]] = mapped_column(JSON, default=list)
    lesson_id: Mapped[int | None] = mapped_column(
        ForeignKey("lessons.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
