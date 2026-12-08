from datetime import datetime

from sqlalchemy import ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.db.base import Base


class GrammarQuizResultORM(Base):
    __tablename__ = "grammar_quiz_results"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), primary_key=True)
    result_type: Mapped[str]
    taken_at: Mapped[datetime] = mapped_column(server_default=func.now())

    def __repr__(self) -> str:
        return f"<GrammarQuizResult(user_id={self.user_id}, type='{self.result_type}')>"
