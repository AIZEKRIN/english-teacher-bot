from datetime import datetime

from sqlalchemy import String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.db.base import Base


class LessonORM(Base):
    __tablename__ = "lessons"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    title: Mapped[str]
    content: Mapped[str] = mapped_column(Text)
    level: Mapped[str]
    category: Mapped[str]
    skill: Mapped[str] = mapped_column(String(40), default="general", index=True)
    topic: Mapped[str] = mapped_column(String(120), default="general", index=True)
    difficulty: Mapped[int] = mapped_column(default=1, index=True)
    order_num: Mapped[int] = mapped_column(default=0)
    # AI-сгенерированный полный материал урока (кэш; генерится один раз).
    full_content: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_generated_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    def __repr__(self) -> str:
        return f"<Lesson(id={self.id}, title='{self.title}')>"
