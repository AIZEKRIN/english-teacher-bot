"""E2E первой сессии новичка: /start → онбординг → урок → тест → XP.

Проверяет связность пути «за 60 секунд» сквозь реальные хендлеры и сервисы на
одной in-memory БД (FakeAI для контента урока). Цель — поймать разрывы/тупики
первого опыта, а не покрытие.
"""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from src.application.services import AssessmentService, UserService
from src.application.services import onboarding_service as ob
from src.application.services.adaptive_learning_service import AdaptiveLearningService
from src.application.services.engagement_service import EngagementService
from src.application.services.lesson_content_service import LessonContentService
from src.application.services.lesson_service import LessonService
from src.infrastructure.db.models.lesson_orm import LessonORM
from src.infrastructure.db.models.test_orm import TestORM
from src.presentation.handlers import lessons as ls
from src.presentation.handlers import onboarding as onb
from src.presentation.handlers.base import cmd_start

pytestmark = pytest.mark.asyncio

USER_ID = 100


class FakeAI:
    async def chat(self, messages, temperature=0.7, max_tokens=500, **kwargs):
        return json.dumps({
            "content": "📌 Правило\n" + ("Reported speech. " * 40),
            "questions": [
                {"question": f"Q{i}?", "options": ["a", "b", "c", "d"], "correct": i % 4,
                 "explanation": "e", "difficulty": (i % 3) + 1}
                for i in range(6)
            ],
        }, ensure_ascii=False)


def _message(user_id: int = USER_ID, text: str = "") -> MagicMock:
    msg = MagicMock()
    msg.from_user = SimpleNamespace(id=user_id, username="newbie", full_name="Newbie")
    msg.text = text
    msg.answer = AsyncMock()
    msg.bot = MagicMock()
    msg.bot.get_me = AsyncMock(return_value=SimpleNamespace(username="engbot"))
    msg.bot.send_message = AsyncMock()
    return msg


def _callback(data: str, user_id: int = USER_ID) -> MagicMock:
    cb = MagicMock()
    cb.data = data
    cb.from_user = SimpleNamespace(id=user_id, username="newbie", full_name="Newbie")
    cb.answer = AsyncMock()
    cb.bot = MagicMock()
    cb.bot.send_message = AsyncMock()
    cb.message = MagicMock()
    cb.message.answer = AsyncMock()
    cb.message.edit_text = AsyncMock()
    return cb


def _fsm() -> FSMContext:
    return FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=USER_ID, user_id=USER_ID))


async def _seed_lesson(uow) -> int:
    async with uow:
        lesson = LessonORM(title="Reported speech", content="stub", level="B2",
                           category="grammar", full_content="📌 Правило\n" + ("текст " * 100))
        uow._session.add(lesson)
        await uow._session.flush()
        for i in range(6):
            uow._session.add(TestORM(lesson_id=lesson.id, question=f"Q{i}?",
                                     options=["a", "b", "c", "d"], correct=i % 4,
                                     explanation="e", difficulty=(i % 3) + 1, source="ai"))
        await uow._session.flush()
        return lesson.id


async def test_new_user_full_first_session(uow, session_factory):
    lesson_id = await _seed_lesson(uow)
    users = UserService(uow)
    assessment = AssessmentService(uow)
    engagement = EngagementService(uow)
    lessons = LessonService(uow)
    content = LessonContentService(uow, FakeAI())
    adaptive = AdaptiveLearningService(uow)

    # 1) /start — новичок видит онбординг-хук (wow-in-60s), без профиля.
    start_msg = _message()
    await cmd_start(start_msg, SimpleNamespace(args=""), users, assessment, engagement)
    assert await users.get_user(USER_ID) is not None
    assert await ob.get_stage(uow, USER_ID) == ob.STAGE_NEW
    cbs = [b.callback_data for row in start_msg.answer.await_args.kwargs["reply_markup"].inline_keyboard for b in row]
    assert "ob:demo" in cbs and "ob:full" in cbs

    await users.touch(USER_ID)  # эмулируем RegistrationMiddleware (обновление стрика)

    # 2) «Позже, сразу к урокам» → стадия tested.
    await onb.ob_skip_test(_callback("ob:skip_test"), users)
    assert await ob.get_stage(uow, USER_ID) == ob.STAGE_TESTED

    # 3) Список уроков → карточка урока → старт теста.
    await ls.show_lessons(_message(), assessment, adaptive)
    detail = _callback(f"lesson:{lesson_id}")
    await ls.show_lesson_detail(detail, lessons, content)
    detail.message.edit_text.assert_awaited()

    state = _fsm()
    await ls.start_test(_callback(f"test:{lesson_id}"), state, lessons, content, adaptive)
    assert (await state.get_data())["total"] == 5

    # 4) Проходим все 5 вопросов верно → финиш с XP.
    for q in range(5):
        correct = (await state.get_data())["tests"][q]["correct"]
        await ls.process_answer(_callback(f"answer:{q}:{correct}"), state, lessons, users, adaptive, FakeAI())

    # 5) Итог первой сессии: FSM очищен, начислен XP/стрик, онбординг — graduate.
    assert await state.get_state() is None
    user = await users.get_user(USER_ID)
    assert user.xp > 0
    assert user.streak >= 1
    assert await ob.get_stage(uow, USER_ID) == ob.STAGE_GRADUATE
