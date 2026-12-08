from datetime import datetime

from sqlalchemy import JSON, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.db.base import Base


class DuelORM(Base):
    __tablename__ = "duels"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    player1_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"))
    player2_id: Mapped[int | None] = mapped_column(ForeignKey("users.user_id"), nullable=True)
    status: Mapped[str] = mapped_column(default="waiting")
    questions: Mapped[list[dict]] = mapped_column(JSON, default=list)
    p1_answers: Mapped[list[int | None]] = mapped_column(JSON, default=list)
    p2_answers: Mapped[list[int | None]] = mapped_column(JSON, default=list)
    p1_score: Mapped[int] = mapped_column(default=0)
    p2_score: Mapped[int] = mapped_column(default=0)
    winner_id: Mapped[int | None] = mapped_column(ForeignKey("users.user_id"), nullable=True)
    current_question: Mapped[int] = mapped_column(default=0)
    question_deadline_at: Mapped[datetime | None] = mapped_column(nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None]

    def __repr__(self) -> str:
        return f"<Duel(id={self.id}, status='{self.status}')>"
