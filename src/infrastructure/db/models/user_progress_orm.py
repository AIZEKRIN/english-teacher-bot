from datetime import datetime

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.db.base import Base


class UserProgressORM(Base):
    __tablename__ = "user_progress"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id"), primary_key=True
    )
    lesson_id: Mapped[int] = mapped_column(
        ForeignKey("lessons.id"), primary_key=True
    )
    completed: Mapped[bool] = mapped_column(default=False)
    score: Mapped[int | None]
    completed_at: Mapped[datetime | None]

    def __repr__(self) -> str:
        return f"<UserProgress(user_id={self.user_id}, lesson_id={self.lesson_id})>"
