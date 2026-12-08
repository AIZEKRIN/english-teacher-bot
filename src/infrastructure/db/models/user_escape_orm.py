from datetime import datetime

from sqlalchemy import ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.db.base import Base


class UserEscapeORM(Base):
    __tablename__ = "user_escape"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), primary_key=True)
    room_id: Mapped[str] = mapped_column(primary_key=True)
    current_puzzle: Mapped[int] = mapped_column(default=0)
    completed: Mapped[bool] = mapped_column(default=False)
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    completed_at: Mapped[datetime | None]

    def __repr__(self) -> str:
        return f"<UserEscape(user_id={self.user_id}, room_id='{self.room_id}')>"
