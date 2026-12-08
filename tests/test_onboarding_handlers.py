"""Хендлер-тесты онбординга: стадии (только растут) и раскрытие меню.

Хендлеры вызываются напрямую: фейковые CallbackQuery/Message + FSMContext на
MemoryStorage. Проверяем переходы стадий об/меню и инвариант «стадия не
откатывается» (иначе раскрытый функционал «пропадал» бы).
"""
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from src.application.services import onboarding_service as ob
from src.application.services.user_service import UserService
from src.presentation.handlers.onboarding import (
    OnboardingFSM,
    ob_demo,
    ob_full_menu,
    ob_full_menu_text,
    ob_skip_test,
)

pytestmark = pytest.mark.asyncio


def _callback(user_id: int) -> MagicMock:
    cb = MagicMock()
    cb.from_user = MagicMock(id=user_id)
    cb.answer = AsyncMock()
    cb.message = MagicMock()
    cb.message.answer = AsyncMock()
    return cb


def _message(user_id: int) -> MagicMock:
    msg = MagicMock()
    msg.from_user = MagicMock(id=user_id)
    msg.answer = AsyncMock()
    return msg


def _fsm(user_id: int) -> FSMContext:
    key = StorageKey(bot_id=1, chat_id=user_id, user_id=user_id)
    return FSMContext(storage=MemoryStorage(), key=key)


async def test_ob_skip_test_sets_tested_stage(uow):
    users = UserService(uow)
    cb = _callback(1)
    await ob_skip_test(cb, users)
    assert await ob.get_stage(uow, 1) == ob.STAGE_TESTED
    cb.message.answer.assert_awaited()


async def test_ob_full_menu_graduates(uow):
    users = UserService(uow)
    cb = _callback(2)
    await ob_full_menu(cb, users)
    assert await ob.get_stage(uow, 2) == ob.STAGE_GRADUATE
    cb.message.answer.assert_awaited()


async def test_ob_full_menu_text_graduates(uow):
    users = UserService(uow)
    msg = _message(3)
    await ob_full_menu_text(msg, users)
    assert await ob.get_stage(uow, 3) == ob.STAGE_GRADUATE


async def test_stage_never_downgrades(uow):
    """После GRADUATE вызов более ранней стадии её не откатывает."""
    users = UserService(uow)
    await ob_full_menu(_callback(4), users)  # → GRADUATE
    await ob_skip_test(_callback(4), users)  # → TESTED, но не должен откатить
    assert await ob.get_stage(uow, 4) == ob.STAGE_GRADUATE


async def test_ob_demo_enters_voice_state(uow):
    """Демо-челлендж переводит в состояние ожидания голосового."""
    tts = MagicMock()
    tts.synthesize = AsyncMock(return_value=None)  # без реального TTS
    cb = _callback(5)
    state = _fsm(5)
    await ob_demo(cb, state, tts)
    assert await state.get_state() == OnboardingFSM.demo_voice.state
    cb.message.answer.assert_awaited()
