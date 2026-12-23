from datetime import datetime, timedelta

from sqlalchemy import func, or_, select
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
                or_(
                    VocabularyWordORM.next_review <= now,
                    VocabularyWordORM.repetitions == 0,
                )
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

    async def search_words(self, user_id: int, query: str, limit: int = 20) -> list[VocabularyWordORM]:
        """Поиск слов/переводов пользователя по подстроке (без учёта регистра)."""
        needle = f"%{query.strip().lower()}%"
        result = await self._session.execute(
            select(VocabularyWordORM)
            .where(
                VocabularyWordORM.user_id == user_id,
                or_(
                    func.lower(VocabularyWordORM.word).like(needle),
                    func.lower(VocabularyWordORM.translation).like(needle),
                ),
            )
            .order_by(VocabularyWordORM.word)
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
                or_(
                    VocabularyWordORM.next_review <= datetime.now(),
                    VocabularyWordORM.repetitions == 0,
                ),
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
            .where(
                or_(
                    VocabularyWordORM.next_review <= now,
                    VocabularyWordORM.repetitions == 0,
                )
            )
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

    # ─── Редактирование / удаление (словарь) ───
    async def get_word(self, word_id: int, user_id: int) -> VocabularyWordORM | None:
        """Слово по id в рамках пользователя (чужое не отдаём)."""
        result = await self._session.execute(
            select(VocabularyWordORM).where(
                VocabularyWordORM.id == word_id,
                VocabularyWordORM.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def update_word(
        self,
        word_id: int,
        user_id: int,
        *,
        word: str | None = None,
        translation: str | None = None,
        set_context: bool = False,
        context: str | None = None,
    ) -> VocabularyWordORM | None:
        """Обновляет поля слова (только принадлежащего пользователю)."""
        obj = await self.get_word(word_id, user_id)
        if obj is None:
            return None
        if word is not None:
            obj.word = word
        if translation is not None:
            obj.translation = translation
        if set_context:
            obj.context = context
        await self._session.flush()
        return obj

    async def delete_word(self, word_id: int, user_id: int) -> bool:
        """Удаляет слово пользователя. False, если не найдено."""
        obj = await self.get_word(word_id, user_id)
        if obj is None:
            return False
        await self._session.delete(obj)
        await self._session.flush()
        return True

    # ─── Для профиля и достижения vocab_50 (Шаг B) ───
    async def count_words(self, user_id: int) -> int:
        """Сколько слов в словаре пользователя."""
        result = await self._session.execute(
            select(func.count())
            .select_from(VocabularyWordORM)
            .where(VocabularyWordORM.user_id == user_id)
        )
        return result.scalar_one()
