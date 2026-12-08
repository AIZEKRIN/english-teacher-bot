from datetime import datetime

from sqlalchemy import ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.db.base import Base


class DailyQuestORM(Base):
    __tablename__ = "daily_quests"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"))
    quest_type: Mapped[str]
    description: Mapped[str]
    target: Mapped[int] = mapped_column(default=1)
    current: Mapped[int] = mapped_column(default=0)
    completed: Mapped[bool] = mapped_column(default=False)
    reward_xp: Mapped[int] = mapped_column(default=50)
    date: Mapped[datetime]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    def __repr__(self) -> str:
        return f"<DailyQuest(type='{self.quest_type}', completed={self.completed})>"
