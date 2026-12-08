from datetime import datetime

from sqlalchemy import ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.db.base import Base


class UserMistakeORM(Base):
    __tablename__ = "user_mistakes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), index=True)
    question: Mapped[str]
    user_answer: Mapped[str]
    correct_answer: Mapped[str]
    explanation: Mapped[str | None]
    lesson_title: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    def __repr__(self) -> str:
        return f"<UserMistake(user_id={self.user_id})>"
