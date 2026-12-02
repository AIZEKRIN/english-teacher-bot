from datetime import datetime

from sqlalchemy import func, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.db.base import Base


class TestORM(Base):
    __tablename__ = "tests"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id"))
    question: Mapped[str]
    options: Mapped[list[str]] = mapped_column(JSON)
    correct: Mapped[int]
    explanation: Mapped[str | None]
    difficulty: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    def __repr__(self) -> str:
        return f"<Test(id={self.id}, lesson_id={self.lesson_id})>"