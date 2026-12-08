from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.db.models.vocabulary_orm import VocabularyWordORM


class VocabularyRepository:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def get_due_words(self, user_id: int, limit: int = 10) -> list[VocabularyWordORM]:
        now = datetime.now()
        result = await self._session.execute(
            select(VocabularyWordORM)
            .where(
                VocabularyWordORM.user_id == user_id,
                VocabularyWordORM.next_review <= now
            )
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_user_words(self, user_id: int, limit: int = 50) -> list[VocabularyWordORM]:
        """Все слова пользователя (для раздела «Мои слова»), новые сверху."""
        result = await self._session.execute(
            select(VocabularyWordORM)
            .where(VocabularyWordORM.user_id == user_id)
            .order_by(VocabularyWordORM.created_at.desc(), VocabularyWordORM.id.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def count_due_words(self, user_id: int) -> int:
        """Сколько слов пользователя ждут повторения прямо сейчас."""
        result = await self._session.execute(
            select(func.count())
            .select_from(VocabularyWordORM)
            .where(
                VocabularyWordORM.user_id == user_id,
                VocabularyWordORM.next_review <= datetime.now(),
            )
        )
        return result.scalar_one()

    async def get_due_counts_by_user(self) -> list[tuple[int, int]]:
        """Сколько слов на повторение у каждого пользователя (для напоминаний).

        Возвращает список (user_id, count) только для тех, у кого есть
        слова с next_review <= now. Время naive local — как в get_due_words.
        """
        now = datetime.now()
        result = await self._session.execute(
            select(VocabularyWordORM.user_id, func.count())
            .where(VocabularyWordORM.next_review <= now)
            .group_by(VocabularyWordORM.user_id)
        )
        return [(int(uid), int(cnt)) for uid, cnt in result.all()]

    async def add_word(self, user_id: int, word: str, translation: str, context: str | None = None) -> VocabularyWordORM:
        word_obj = VocabularyWordORM(
            user_id=user_id,
            word=word,
            translation=translation,
            context=context,
            next_review=datetime.now() + timedelta(days=1)
        )
        self._session.add(word_obj)
        await self._session.flush()
        return word_obj

    async def update_sm2(self, word_id: int, quality: int) -> None:
        result = await self._session.execute(
            select(VocabularyWordORM).where(VocabularyWordORM.id == word_id)
        )
        word = result.scalar_one_or_none()
        if not word:
            return

        if quality >= 3:
            word.repetitions += 1
            word.interval = max(1, int(word.interval * word.ease_factor))
        else:
            word.repetitions = 0
            word.interval = 1

        word.ease_factor = max(1.3, word.ease_factor + 0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02))
        word.next_review = datetime.now() + timedelta(days=word.interval)

    # ─── Для профиля и достижения vocab_50 (Шаг B) ───
    async def count_words(self, user_id: int) -> int:
        """Сколько слов в словаре пользователя."""
        result = await self._session.execute(
            select(func.count())
            .select_from(VocabularyWordORM)
            .where(VocabularyWordORM.user_id == user_id)
        )
        return result.scalar_one()
