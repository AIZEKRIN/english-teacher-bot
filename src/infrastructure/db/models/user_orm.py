from datetime import datetime

from sqlalchemy import func
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.db.base import Base


class UserORM(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(unique=True)
    username: Mapped[str | None]
    full_name: Mapped[str | None]
    xp: Mapped[int] = mapped_column(default=0)
    rank: Mapped[str] = mapped_column(default="Beginner")
    streak: Mapped[int] = mapped_column(default=0)
    max_streak: Mapped[int] = mapped_column(default=0)
    last_activity: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    interests: Mapped[str | None]
    total_correct: Mapped[int] = mapped_column(default=0)
    total_questions: Mapped[int] = mapped_column(default=0)
    grammar_score: Mapped[int] = mapped_column(default=0)
    referred_by: Mapped[int | None]
    referrals_count: Mapped[int] = mapped_column(default=0)
    # Модерация и подписка (этап 3: ручное управление из админки;
    # оплата Stars подключится в этапе 2 поверх этих же полей).
    is_banned: Mapped[bool] = mapped_column(default=False, server_default="0")
    is_premium: Mapped[bool] = mapped_column(default=False, server_default="0")
    premium_until: Mapped[datetime | None]

    def __repr__(self) -> str:
        return f"<User(user_id={self.user_id}, username='{self.username}')>"
