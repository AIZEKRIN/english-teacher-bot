from datetime import datetime

from sqlalchemy import ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.db.base import Base


class VocabularyWordORM(Base):
    __tablename__ = "vocabulary"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"))
    word: Mapped[str]
    translation: Mapped[str]
    context: Mapped[str | None]
    level: Mapped[int] = mapped_column(default=1)
    next_review: Mapped[datetime]
    interval: Mapped[int] = mapped_column(default=1)
    repetitions: Mapped[int] = mapped_column(default=0)
    ease_factor: Mapped[float] = mapped_column(default=2.5)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    def __repr__(self) -> str:
        return f"<VocabularyWord(word='{self.word}', user_id={self.user_id})>"
