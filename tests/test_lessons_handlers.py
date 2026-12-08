"""Хендлер-тесты урока: старт и прохождение теста без рассинхрона контрактов.

История бага: `start_test` распаковывал результат `pick_test_questions` как
ORM-объекты (`t.id`, `t.options`) и падал с
`AttributeError: 'dict' object has no attribute 'id'`, когда сервис вернул
plain-dict снапшоты. Здесь хендлер вызывается напрямую (без Dispatcher и без
сети): фейковые CallbackQuery/FSMContext + реальные сервисы на in-memory БД.
"""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from src.application.services.adaptive_learning_service import AdaptiveLearningService
from src.application.services.lesson_content_service import LessonContentService
from src.application.services.lesson_service import LessonService
from src.application.services.user_service import UserService
from src.infrastructure.db.models.lesson_orm import LessonORM
from src.infrastructure.db.models.test_orm import TestORM
from src.presentation.handlers.lessons import TestFSM, process_answer, start_test

pytestmark = pytest.mark.asyncio

USER_ID = 100


class FakeAI:
    """Минимальная замена AIClient: возвращает валидный lesson-payload."""

    async def chat(self, messages, temperature=0.7, max_tokens=500, **kwargs):
        return json.dumps(
            {
                "content": "📌 Правило\n" + ("Reported speech. " * 40),
                "questions": [
                    {
                        "question": f"Q{i}?",
                        "options": ["a", "b", "c", "d"],
                        "correct": i % 4,
                        "explanation": "потому что",
                        "difficulty": (i % 3) + 1,
                    }
                    for i in range(6)
                ],
            },
            ensure_ascii=False,
        )


async def _seed_lesson(uow) -> int:
    """Урок с кэшем full_content (материал готов) и банком из 6 AI-вопросов."""
    async with uow:
        lesson = LessonORM(
            title="Reported speech",
            content="stub",
            level="B2",
            category="grammar",
            full_content="📌 Правило\n" + ("текст материала " * 100),
        )
        uow._session.add(lesson)
        await uow._session.flush()
        for i in range(6):
            uow._session.add(TestORM(
                lesson_id=lesson.id,
                question=f"Q{i}?",
                options=["a", "b", "c", "d"],
                correct=i % 4,
                explanation="e",
                difficulty=(i % 3) + 1,
                source="ai",
            ))
        await uow._session.flush()
        return lesson.id


def _services(uow):
    return (
        LessonService(uow),
        LessonContentService(uow, FakeAI()),
        AdaptiveLearningService(uow),
        UserService(uow),
    )


def _callback(data: str, user_id: int = USER_ID):
    cb = MagicMock()
    cb.data = data
    cb.from_user = SimpleNamespace(id=user_id)
    cb.answer = AsyncMock()
    cb.message = MagicMock()
    cb.message.answer = AsyncMock()
    cb.message.edit_text = AsyncMock()
    return cb


def _fsm() -> FSMContext:
    storage = MemoryStorage()
    key = StorageKey(bot_id=1, chat_id=USER_ID, user_id=USER_ID)
    return FSMContext(storage=storage, key=key)


async def test_start_test_builds_dict_snapshot_and_sends_question(uow):
    """Старт теста не падает, снапшот — plain dict, первый вопрос отправлен."""
    lesson_id = await _seed_lesson(uow)
    lesson_service, content_service, adaptive, _ = _services(uow)
    cb = _callback(f"test:{lesson_id}")
    state = _fsm()

    await start_test(cb, state, lesson_service, content_service, adaptive)

    data = await state.get_data()
    assert await state.get_state() == TestFSM.taking_test.state
    assert data["total"] == 5
    assert data["current"] == 0
    snapshots = data["tests"]
    assert len(snapshots) == 5
    for q in snapshots:
        # Именно dict: на ORM-объектах здесь был баг `t.id`/`t.options`.
        assert isinstance(q, dict)
        assert {"id", "lesson_id", "question", "options", "correct", "explanation"} <= set(q)
        assert 0 <= q["correct"] < len(q["options"])
    cb.message.answer.assert_awaited()  # первый вопрос улетел пользователю


async def test_process_answer_correct_advances_and_scores(uow):
    lesson_id = await _seed_lesson(uow)
    lesson_service, content_service, adaptive, user_service = _services(uow)
    await user_service.register(USER_ID, "u", "U")
    cb = _callback(f"test:{lesson_id}")
    state = _fsm()
    await start_test(cb, state, lesson_service, content_service, adaptive)

    correct = (await state.get_data())["tests"][0]["correct"]
    answer_cb = _callback(f"answer:0:{correct}")
    await process_answer(answer_cb, state, lesson_service, user_service, adaptive, FakeAI())

    data = await state.get_data()
    assert data["score"] == 1
    assert data["current"] == 1
    answer_cb.message.edit_text.assert_awaited()  # показали вердикт по ответу


async def test_process_answer_wrong_records_mistake_and_no_score(uow):
    lesson_id = await _seed_lesson(uow)
    lesson_service, content_service, adaptive, user_service = _services(uow)
    await user_service.register(USER_ID, "u", "U")
    cb = _callback(f"test:{lesson_id}")
    state = _fsm()
    await start_test(cb, state, lesson_service, content_service, adaptive)

    first = (await state.get_data())["tests"][0]
    wrong = (first["correct"] + 1) % len(first["options"])
    answer_cb = _callback(f"answer:0:{wrong}")
    await process_answer(answer_cb, state, lesson_service, user_service, adaptive, FakeAI())

    data = await state.get_data()
    assert data["score"] == 0
    assert data["current"] == 1
    async with uow:
        assert await uow.mistakes.count(USER_ID) == 1  # ошибка записана


async def test_process_answer_stale_click_is_ignored(uow):
    """Повторный/старый клик (номер вопроса != текущего) не начисляет XP."""
    lesson_id = await _seed_lesson(uow)
    lesson_service, content_service, adaptive, user_service = _services(uow)
    await user_service.register(USER_ID, "u", "U")
    cb = _callback(f"test:{lesson_id}")
    state = _fsm()
    await start_test(cb, state, lesson_service, content_service, adaptive)

    stale = _callback("answer:1:0")  # ждём вопрос 0, а пришёл клик по 1-му
    await process_answer(stale, state, lesson_service, user_service, adaptive, FakeAI())

    data = await state.get_data()
    assert data["current"] == 0
    assert data["score"] == 0
    stale.message.edit_text.assert_not_awaited()


async def test_full_pass_through_finishes_and_clears_state(uow):
    lesson_id = await _seed_lesson(uow)
    lesson_service, content_service, adaptive, user_service = _services(uow)
    await user_service.register(USER_ID, "u", "U")
    cb = _callback(f"test:{lesson_id}")
    state = _fsm()
    await start_test(cb, state, lesson_service, content_service, adaptive)

    total = (await state.get_data())["total"]
    last_cb = None
    for q_num in range(total):
        correct = (await state.get_data())["tests"][q_num]["correct"]
        last_cb = _callback(f"answer:{q_num}:{correct}")
        await process_answer(
            last_cb, state, lesson_service, user_service, adaptive, FakeAI()
        )

    # _finish_test завершил тест и очистил FSM.
    assert await state.get_state() is None
    texts = [call.args[0] for call in last_cb.message.answer.await_args_list]
    assert any("Тест завершён" in t for t in texts)
