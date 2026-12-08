"""Хендлер-тесты грамматика-квиза: прогресс, финиш с XP, антидубль попыток.

Хендлеры вызываются напрямую: фейковые Message/CallbackQuery/FSMContext +
реальные UserService/antifarm на in-memory БД.
"""
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from src.application.unit_of_work import UnitOfWork
from src.presentation.handlers import quiz
from src.presentation.handlers.quiz import QUIZ, QuizFSM

pytestmark = pytest.mark.asyncio

USER_ID = 100


def _message(user_id: int = USER_ID) -> MagicMock:
    msg = MagicMock()
    msg.from_user = MagicMock(id=user_id)
    msg.answer = AsyncMock()
    return msg


def _callback(data: str, user_id: int = USER_ID) -> MagicMock:
    cb = MagicMock()
    cb.data = data
    cb.from_user = MagicMock(id=user_id)
    cb.answer = AsyncMock()
    cb.message = MagicMock()
    cb.message.answer = AsyncMock()
    return cb


def _fsm(user_id: int = USER_ID) -> FSMContext:
    key = StorageKey(bot_id=1, chat_id=user_id, user_id=user_id)
    return FSMContext(storage=MemoryStorage(), key=key)


async def test_quiz_start_enters_state_and_sends_first_question():
    state = _fsm()
    msg = _message()
    await quiz.quiz_start(msg, state)
    assert await state.get_state() == QuizFSM.taking.state
    data = await state.get_data()
    assert data["q_num"] == 0
    assert data["answers"] == []
    assert msg.answer.await_count == 2  # интро + вопрос


async def test_quiz_answer_advances_to_next_question(uow, user_service):
    state = _fsm()
    await state.set_state(QuizFSM.taking)
    await state.update_data(q_num=0, answers=[])
    cb = _callback("qopt:0")
    await quiz.quiz_answer(cb, state, user_service)
    data = await state.get_data()
    assert data["q_num"] == 1
    assert len(data["answers"]) == 1
    cb.answer.assert_awaited()


async def test_quiz_finish_awards_xp_and_clears_state(uow, user_service, session_factory):
    await user_service.register(USER_ID, "u", "U")
    state = _fsm()
    await state.set_state(QuizFSM.taking)
    # 4 из 5 уже отвечено, остался последний вопрос
    await state.update_data(q_num=len(QUIZ) - 1, answers=["present_simple"] * (len(QUIZ) - 1))
    cb = _callback("qopt:0")

    await quiz.quiz_answer(cb, state, user_service)

    assert await state.get_state() is None  # финиш → state.clear()
    assert any("Результат готов" in c.args[0] for c in cb.message.answer.await_args_list)
    async with session_factory() as session:
        fresh = UnitOfWork(session)
        assert (await fresh.users.get_by_telegram_id(USER_ID)).xp == 20
