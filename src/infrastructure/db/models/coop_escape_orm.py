from datetime import datetime

from sqlalchemy import ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.db.base import Base


class CoopEscapeORM(Base):
    __tablename__ = "coop_escape"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    room_code: Mapped[str] = mapped_column(unique=True)
    player1_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"))
    player2_id: Mapped[int | None] = mapped_column(ForeignKey("users.user_id"), nullable=True)
    room_id: Mapped[str]
    current_puzzle: Mapped[int] = mapped_column(default=0)
    completed: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    def __repr__(self) -> str:
        return f"<CoopEscape(code='{self.room_code}')>"
