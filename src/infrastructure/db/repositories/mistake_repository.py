from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.db.models.user_mistake_orm import UserMistakeORM


class MistakeRepository:
    """Работа с ошибками ученика для персональных рекомендаций."""

    def __init__(self, session: AsyncSession):
        self._session = session

    async def add(
        self,
        user_id: int,
        question: str,
        user_answer: str,
        correct_answer: str,
        explanation: str | None = None,
        lesson_title: str | None = None,
    ) -> UserMistakeORM:
        mistake = UserMistakeORM(
            user_id=user_id,
            question=question,
            user_answer=user_answer,
            correct_answer=correct_answer,
            explanation=explanation,
            lesson_title=lesson_title,
        )
        self._session.add(mistake)
        await self._session.flush()
        return mistake

    async def recent(self, user_id: int, limit: int = 5) -> list[UserMistakeORM]:
        result = await self._session.execute(
            select(UserMistakeORM)
            .where(UserMistakeORM.user_id == user_id)
            .order_by(UserMistakeORM.created_at.desc(), UserMistakeORM.id.desc())
            .limit(max(1, min(limit, 50)))
        )
        return list(result.scalars().all())

    async def count(self, user_id: int) -> int:
        result = await self._session.execute(
            select(func.count(UserMistakeORM.id)).where(UserMistakeORM.user_id == user_id)
        )
        return int(result.scalar_one())
