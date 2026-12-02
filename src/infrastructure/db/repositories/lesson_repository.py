from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.db.models.lesson_orm import LessonORM
from src.infrastructure.db.models.test_orm import TestORM
from src.infrastructure.db.models.user_progress_orm import UserProgressORM


class LessonRepository:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def get_all(self) -> list[LessonORM]:
        result = await self._session.execute(
            select(LessonORM).order_by(LessonORM.order_num)
        )
        return list(result.scalars().all())

    async def get_by_id(self, lesson_id: int) -> LessonORM | None:
        result = await self._session.execute(
            select(LessonORM).where(LessonORM.id == lesson_id)
        )
        return result.scalar_one_or_none()

    async def get_tests_by_lesson(self, lesson_id: int) -> list[TestORM]:
        result = await self._session.execute(
            select(TestORM).where(TestORM.lesson_id == lesson_id)
        )
        return list(result.scalars().all())

    # ─── Для профиля и достижений (Шаг B) ───
    async def has_completed_lesson(self, user_id: int) -> bool:
        """Есть ли хотя бы один пройденный урок."""
        result = await self._session.execute(
            select(UserProgressORM.user_id)
            .where(
                UserProgressORM.user_id == user_id,
                UserProgressORM.completed == True,  # noqa: E712
            )
            .limit(1)
        )
        return result.first() is not None

    async def count_completed(self, user_id: int) -> int:
        """Сколько уроков пройдено."""
        result = await self._session.execute(
            select(func.count())
            .select_from(UserProgressORM)
            .where(
                UserProgressORM.user_id == user_id,
                UserProgressORM.completed == True,  # noqa: E712
            )
        )
        return result.scalar_one()

    async def get_completed_ids(self, user_id: int) -> set[int]:
        result = await self._session.execute(
            select(UserProgressORM.lesson_id).where(
                UserProgressORM.user_id == user_id,
                UserProgressORM.completed == True,  # noqa: E712
            )
        )
        return {int(row[0]) for row in result.all()}

    async def save_progress(self, user_id: int, lesson_id: int, score: int, completed: bool = True) -> UserProgressORM:
        """Создаёт или обновляет прогресс урока идемпотентно."""
        result = await self._session.execute(
            select(UserProgressORM).where(
                UserProgressORM.user_id == user_id,
                UserProgressORM.lesson_id == lesson_id,
            )
        )
        progress = result.scalar_one_or_none()
        if progress is None:
            progress = UserProgressORM(
                user_id=user_id, lesson_id=lesson_id, completed=completed, score=score,
                completed_at=datetime.now(UTC) if completed else None,
            )
            self._session.add(progress)
        else:
            progress.completed = completed
            progress.score = score
            if completed and progress.completed_at is None:
                progress.completed_at = datetime.now(UTC)
        await self._session.flush()
        return progress
