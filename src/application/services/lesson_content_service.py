"""Сервис учебного контента: AI-генерация с кэшем в БД + подбор вопросов."""
from __future__ import annotations

import logging
import random
from datetime import UTC, datetime

from src.application.services.lesson_ai import generate_lesson_content
from src.application.unit_of_work import UnitOfWork
from src.infrastructure.ai.ai_client import AIClient

logger = logging.getLogger(__name__)

QUESTIONS_PER_TEST = 5


class LessonContentService:
    def __init__(self, uow: UnitOfWork, ai_client: AIClient) -> None:
        self._uow = uow
        self._ai = ai_client

    async def ensure_content(self, lesson_id: int, force: bool = False) -> str | None:
        """Полный материал урока: кэш из БД или AI-генерация (один раз на урок)."""
        lesson = await self._uow.lessons.get_by_id(lesson_id)
        if lesson is None:
            return None
        if lesson.full_content and not force:
            return lesson.full_content

        payload = await generate_lesson_content(self._ai, lesson.title, lesson.level)
        async with self._uow:
            lesson = await self._uow.lessons.get_by_id(lesson_id)
            lesson.full_content = payload["content"]
            lesson.content_generated_at = datetime.now(UTC)
            # Банк вопросов: добавляем AI-банк, если его ещё нет.
            existing = await self._uow.lessons.get_tests_by_lesson(lesson_id)
            has_ai_bank = any(getattr(t, "source", "seed") == "ai" for t in existing)
            if not has_ai_bank or force:
                from src.infrastructure.db.models.test_orm import TestORM

                for q in payload["questions"]:
                    self._uow._session.add(TestORM(
                        lesson_id=lesson_id,
                        question=q["question"],
                        options=q["options"],
                        correct=q["correct"],
                        explanation=q["explanation"],
                        difficulty=q["difficulty"],
                        source="ai",
                    ))
                await self._uow._session.flush()
        logger.info("LESSON_CONTENT: урок %d наполнен (%d вопросов в банке)", lesson_id, len(payload["questions"]))
        return payload["content"]

    async def pick_test_questions(self, lesson_id: int, mastery: int | None = None) -> list:
        """5 случайных вопросов из банка с учётом mastery (адаптивная сложность).

        Варианты ответов перемешиваются при каждом показе — защита от
        заучивания позиции правильного ответа.
        """
        from src.application.services.lesson_ai import _shuffle_options

        tests = await self._uow.lessons.get_tests_by_lesson(lesson_id)
        ai_bank = [t for t in tests if getattr(t, "source", "seed") == "ai"]
        pool = ai_bank if len(ai_bank) >= QUESTIONS_PER_TEST else tests
        if not pool:
            return []
        if mastery is not None and ai_bank:
            target = 1 if mastery < 40 else (2 if mastery < 70 else 3)
            preferred = [t for t in pool if t.difficulty == target]
            others = [t for t in pool if t.difficulty != target]
            random.shuffle(preferred)
            random.shuffle(others)
            picked = (preferred + others)[:QUESTIONS_PER_TEST]
        else:
            picked = random.sample(pool, min(QUESTIONS_PER_TEST, len(pool)))
        random.shuffle(picked)
        # Перемешиваем варианты каждого вопроса (снапшот для FSM).
        result = []
        for t in picked:
            opts = t.options if isinstance(t.options, list) else __import__("json").loads(t.options)
            shuffled = _shuffle_options({"options": list(opts), "correct": t.correct})
            result.append({
                "id": t.id,
                "lesson_id": t.lesson_id,
                "question": t.question,
                "options": shuffled["options"],
                "correct": shuffled["correct"],
                "explanation": getattr(t, "explanation", None),
                "difficulty": t.difficulty,
            })
        return result
