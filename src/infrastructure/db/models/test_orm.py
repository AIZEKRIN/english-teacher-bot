from datetime import datetime

from sqlalchemy import JSON, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.db.base import Base


class TestORM(Base):
    """ORM-модель вопроса теста (таблица tests).

    `__test__ = False` — указание pytest не пытаться собирать этот класс
    как набор тестов (префикс Test вызывал PytestCollectionWarning).
    """
    __test__ = False
    __tablename__ = "tests"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id"))
    question: Mapped[str]
    options: Mapped[list[str]] = mapped_column(JSON)
    correct: Mapped[int]
    explanation: Mapped[str | None]
    difficulty: Mapped[int] = mapped_column(default=1)
    source: Mapped[str] = mapped_column(String(20), default="seed", server_default="seed")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    def __repr__(self) -> str:
        return f"<Test(id={self.id}, lesson_id={self.lesson_id})>"
