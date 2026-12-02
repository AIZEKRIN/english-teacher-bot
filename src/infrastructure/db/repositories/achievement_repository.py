from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.db.models.achievement_orm import AchievementORM


class AchievementRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def has(self, user_id: int, achievement_type: str) -> bool:
        """Проверяет, есть ли достижение у пользователя."""
        result = await self._session.execute(
            select(AchievementORM.id).where(
                AchievementORM.user_id == user_id,
                AchievementORM.achievement_type == achievement_type,
            ).limit(1)
        )
        return result.first() is not None

    async def unlock(self, user_id: int, achievement_type: str) -> bool:
        """Выдаёт достижение. Возвращает True, если выдано впервые."""
        if await self.has(user_id, achievement_type):
            return False
        try:
            async with self._session.begin_nested():
                self._session.add(
                    AchievementORM(user_id=user_id, achievement_type=achievement_type)
                )
                await self._session.flush()
        except IntegrityError:
            # Не уничтожаем внешнюю транзакцию при гонке уникального индекса.
            return False
        return True

    async def get_user_achievements(self, user_id: int) -> list[str]:
        """Возвращает список типов достижений пользователя (по времени выдачи)."""
        result = await self._session.execute(
            select(AchievementORM.achievement_type)
            .where(AchievementORM.user_id == user_id)
            .order_by(AchievementORM.unlocked_at)
        )
        return list(result.scalars().all())
