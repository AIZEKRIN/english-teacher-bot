"""Тесты дуэлей (дополнение): меню, создание, поиск/джойн, отмена из списка, назад.

Дополняет test_duels_handlers.py (ответы/финиш/сдача). Фоновый таймер вопроса
подменяем, чтобы не оставлять «спящих» задач.
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from src.application.services.duel_service import DuelService
from src.application.services.user_service import UserService
from src.presentation.handlers import duels as di_duels

pytestmark = pytest.mark.asyncio

FAKE_QUESTIONS = [
    {"question": "Q1", "options": ["a", "b", "c", "d"], "correct": 0, "explanation": "e1"},
    {"question": "Q2", "options": ["a", "b", "c", "d"], "correct": 1, "explanation": "e2"},
    {"question": "Q3", "options": ["a", "b", "c", "d"], "correct": 2, "explanation": "e3"},
]


def _message(user_id: int = 100) -> MagicMock:
    msg = MagicMock()
    msg.from_user = MagicMock(id=user_id)
    msg.chat = MagicMock(id=user_id)
    msg.text = ""
    msg.answer = AsyncMock()
    msg.bot = MagicMock()
    msg.bot.send_message = AsyncMock()
    return msg


def _callback(data: str, user_id: int = 100) -> MagicMock:
    cb = MagicMock()
    cb.data = data
    cb.from_user = MagicMock(id=user_id)
    cb.answer = AsyncMock()
    cb.bot = MagicMock()
    cb.bot.send_message = AsyncMock()
    cb.message = MagicMock()
    cb.message.answer = AsyncMock()
    cb.message.edit_text = AsyncMock()
    return cb


def _fsm(user_id: int = 100) -> FSMContext:
    return FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=user_id, user_id=user_id))


async def _make_waiting(uow, p1: int = 100) -> int:
    with patch.object(uow.duels, "get_random_tests", return_value=FAKE_QUESTIONS):
        created = await DuelService(uow).create_duel(p1)
    return created["duel_id"]


async def test_duel_main_shows_menu():
    state = _fsm()
    msg = _message()
    await di_duels.duel_main(msg, state)
    assert "Дуэли" in msg.answer.await_args.args[0]


async def test_create_duel_success(uow):
    with patch.object(uow.duels, "get_random_tests", return_value=FAKE_QUESTIONS):
        msg = _message()
        await di_duels.create_duel(msg, _fsm(), DuelService(uow))
    assert "создана" in msg.answer.await_args.args[0]


async def test_create_duel_error(uow):
    with patch.object(uow.duels, "get_random_tests", return_value=FAKE_QUESTIONS[:1]):
        msg = _message()
        await di_duels.create_duel(msg, _fsm(), DuelService(uow))
    assert "😕" in msg.answer.await_args.args[0]


async def test_find_duel_none(uow, session_factory):
    msg = _message(user_id=200)
    await di_duels.find_duel(msg, _fsm(200), DuelService(uow), session_factory)
    assert "Свободных дуэлей нет" in msg.answer.await_args.args[0]


async def test_find_duel_joins_and_notifies_creator(uow, session_factory, monkeypatch):
    monkeypatch.setattr(di_duels, "_question_timer", AsyncMock())  # не оставляем таймер
    duel_id = await _make_waiting(uow, p1=100)

    msg = _message(user_id=200)
    state = _fsm(200)
    await di_duels.find_duel(msg, state, DuelService(uow), session_factory)

    assert await state.get_state() == di_duels.DuelFSM.in_duel.state
    assert (await state.get_data())["duel_id"] == duel_id
    msg.bot.send_message.assert_awaited()  # уведомили создателя + вопрос игрокам


async def test_end_duel_from_list_cancels_waiting(uow):
    duel_id = await _make_waiting(uow, p1=100)
    cb = _callback(f"dend:{duel_id}", user_id=100)
    await di_duels.end_duel_from_list(cb, _fsm(100), DuelService(uow), UserService(uow))
    assert cb.answer.await_args.args[0].startswith("✅")
    cb.message.answer.assert_awaited()  # обновлённый список дуэлей


async def test_back_handler_returns_main_menu():
    state = _fsm()
    msg = _message()
    await di_duels.back_handler(msg, state)
    assert "Главное меню" in msg.answer.await_args.args[0]
