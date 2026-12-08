"""Хендлер-тесты диагностики уровня (placement): старт, адаптивность, финиш.

Хендлеры вызываются напрямую: фейковые Message/CallbackQuery/FSMContext +
реальный AssessmentService на in-memory БД.
"""
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from src.application.services.assessment_service import AssessmentService, PlacementResult
from src.presentation.handlers import assessment
from src.presentation.handlers.assessment import QUESTIONS_COUNT, AssessmentFSM

pytestmark = pytest.mark.asyncio

USER_ID = 100

QUESTION = {
    "id": "seed_q1", "question": "Pick the form", "options": ["a", "b", "c"],
    "correct": 1, "difficulty": 2, "skill": "grammar",
}


def _callback(data: str, user_id: int = USER_ID) -> MagicMock:
    cb = MagicMock()
    cb.data = data
    cb.from_user = MagicMock(id=user_id)
    cb.answer = AsyncMock()
    cb.message = MagicMock()
    cb.message.answer = AsyncMock()
    cb.message.edit_text = AsyncMock()
    return cb


def _message(user_id: int = USER_ID) -> MagicMock:
    msg = MagicMock()
    msg.from_user = MagicMock(id=user_id)
    msg.answer = AsyncMock()
    return msg


def _fsm(user_id: int = USER_ID) -> FSMContext:
    key = StorageKey(bot_id=1, chat_id=user_id, user_id=user_id)
    return FSMContext(storage=MemoryStorage(), key=key)


async def _enter(state: FSMContext, **data) -> None:
    await state.set_state(AssessmentFSM.taking)
    base = {"answers": [], "used_ids": [], "difficulty": 2, "current": 0}
    base.update(data)
    await state.update_data(**base)


async def test_start_without_profile_enters_state(uow):
    svc = AssessmentService(uow)
    cb = _callback("assessment:start")
    state = _fsm()
    await assessment.start_assessment(cb, state, svc)
    assert await state.get_state() == AssessmentFSM.taking.state
    data = await state.get_data()
    assert data["current"] == 0 and data["answers"] == []
    cb.message.answer.assert_awaited()


async def test_start_with_existing_profile_shows_level_and_does_not_restart(uow):
    svc = AssessmentService(uow)
    await svc.save_result(USER_ID, PlacementResult("B1", 8, 12, 70, {"grammar": 80}))
    cb = _callback("assessment:start")
    state = _fsm()
    await assessment.start_assessment(cb, state, svc)
    assert await state.get_state() is None  # не перезапускаем тест
    assert cb.answer.await_args.args[0] == "Уровень уже определён"
    assert "B1" in cb.message.answer.await_args.args[0]


async def test_correct_answer_raises_difficulty(uow):
    svc = AssessmentService(uow)
    state = _fsm()
    await _enter(state, difficulty=2, current=0, current_question=QUESTION)
    cb = _callback("assessment:answer:0:1")  # верный индекс
    await assessment.answer_assessment(cb, state, svc)
    data = await state.get_data()
    assert data["current"] == 1
    assert data["difficulty"] == 3
    cb.message.edit_text.assert_awaited()


async def test_wrong_answer_lowers_difficulty(uow):
    svc = AssessmentService(uow)
    state = _fsm()
    await _enter(state, difficulty=2, current=0, current_question=QUESTION)
    cb = _callback("assessment:answer:0:0")  # неверный индекс
    await assessment.answer_assessment(cb, state, svc)
    data = await state.get_data()
    assert data["difficulty"] == 1


async def test_stale_step_is_ignored(uow):
    svc = AssessmentService(uow)
    state = _fsm()
    await _enter(state, current=0, current_question=QUESTION)
    cb = _callback("assessment:answer:1:0")  # шаг 1, а ждём 0
    await assessment.answer_assessment(cb, state, svc)
    cb.message.edit_text.assert_not_awaited()
    assert (await state.get_data())["current"] == 0


async def test_finish_estimates_and_saves_profile(uow):
    svc = AssessmentService(uow)
    state = _fsm()
    last = QUESTIONS_COUNT - 1
    answers = [{"difficulty": 2, "skill": "grammar", "correct": True}] * last
    await _enter(state, current=last, answers=answers, current_question=QUESTION)
    cb = _callback(f"assessment:answer:{last}:1")

    await assessment.answer_assessment(cb, state, svc)

    assert await state.get_state() is None
    assert any("Диагностика завершена" in c.args[0] for c in cb.message.edit_text.await_args_list)
    profile = await svc.get_profile(USER_ID)
    assert profile is not None and profile.cefr_level
