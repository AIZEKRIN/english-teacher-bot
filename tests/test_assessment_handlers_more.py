"""Тесты диагностики (дополнение): повтор, пропуск, меню/команда уровня.

Дополняет test_assessment_handlers.py (start/answer/финиш).
"""
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from src.application.services.assessment_service import AssessmentService, PlacementResult
from src.presentation.handlers import assessment as asm
from src.presentation.handlers.assessment import AssessmentFSM

pytestmark = pytest.mark.asyncio

USER_ID = 100


def _callback(data: str, user_id: int = USER_ID) -> MagicMock:
    cb = MagicMock()
    cb.data = data
    cb.from_user = MagicMock(id=user_id)
    cb.answer = AsyncMock()
    cb.message = MagicMock()
    cb.message.answer = AsyncMock()
    cb.message.edit_text = AsyncMock()
    return cb


def _message(user_id: int = USER_ID, text: str = "") -> MagicMock:
    msg = MagicMock()
    msg.from_user = MagicMock(id=user_id)
    msg.text = text
    msg.answer = AsyncMock()
    return msg


def _fsm(user_id: int = USER_ID) -> FSMContext:
    return FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=user_id, user_id=user_id))


async def test_retake_sets_state_and_sends_question(uow):
    state = _fsm()
    cb = _callback("assessment:retake")
    await asm.retake_assessment(cb, state)
    assert await state.get_state() == AssessmentFSM.taking.state
    assert (await state.get_data())["current"] == 0
    cb.message.answer.assert_awaited()


async def test_skip_clears_state_and_shows_menu(uow):
    state = _fsm()
    await state.set_state(AssessmentFSM.taking)
    cb = _callback("assessment:skip")
    await asm.skip_assessment(cb, state)
    assert await state.get_state() is None
    assert "A2" in cb.message.answer.await_args.args[0]


async def test_level_menu_without_profile_offers_assessment(uow):
    state = _fsm()
    msg = _message(text="🧭 Мой уровень")
    await asm.level_menu(msg, state, AssessmentService(uow))
    assert "определим твой уровень" in msg.answer.await_args.args[0]


async def test_level_menu_with_profile_shows_level(uow):
    await AssessmentService(uow).save_result(USER_ID, PlacementResult("B1", 8, 12, 70, {"grammar": 80}))
    state = _fsm()
    msg = _message(text="🧭 Мой уровень")
    await asm.level_menu(msg, state, AssessmentService(uow))
    assert "B1" in msg.answer.await_args.args[0]


async def test_level_command_with_profile(uow):
    await AssessmentService(uow).save_result(USER_ID, PlacementResult("C1", 10, 12, 80, {}))
    state = _fsm()
    msg = _message(text="/level")
    await asm.level_command(msg, state, AssessmentService(uow))
    assert "C1" in msg.answer.await_args.args[0]
