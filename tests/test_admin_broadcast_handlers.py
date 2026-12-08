"""Хендлер-тесты админ-рассылки: FSM-флоу, guard и запуск фоновой отправки.

Хендлеры вызываются напрямую: фейковые CallbackQuery/Message + FSMContext.
Фоновую задачу рассылки не запускаем (патчим asyncio.create_task), чтобы тест
был детерминированным и не ходил в Telegram.
"""
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from src.application.services.admin_actions_service import AdminActionsService
from src.infrastructure.config.settings import Settings
from src.presentation.handlers import admin as di_admin
from src.presentation.handlers.admin import (
    AdminFSM,
    admin_broadcast_audience,
    admin_broadcast_preview,
    admin_broadcast_send,
)

pytestmark = pytest.mark.asyncio

ADMIN_ID = 1


def _settings() -> Settings:
    return Settings(bot_token="123456:TEST", _env_file=None, ADMIN_IDS="1")


def _callback(data: str, user_id: int) -> MagicMock:
    cb = MagicMock()
    cb.data = data
    cb.from_user = MagicMock(id=user_id)
    cb.answer = AsyncMock()
    cb.bot = MagicMock()
    cb.bot.send_message = AsyncMock()
    cb.message = MagicMock()
    cb.message.answer = AsyncMock()
    cb.message.chat = MagicMock(id=user_id)
    return cb


def _message(user_id: int) -> MagicMock:
    msg = MagicMock()
    msg.from_user = MagicMock(id=user_id)
    msg.answer = AsyncMock()
    return msg


def _fsm(user_id: int) -> FSMContext:
    key = StorageKey(bot_id=1, chat_id=user_id, user_id=user_id)
    return FSMContext(storage=MemoryStorage(), key=key)


async def test_audience_sets_fsm_and_counts(uow, session_factory):
    settings = _settings()
    actions = AdminActionsService(uow, settings, session_factory)
    state = _fsm(ADMIN_ID)
    cb = _callback("adm:bc:all", ADMIN_ID)

    await admin_broadcast_audience(cb, state, settings, actions)

    assert await state.get_state() == AdminFSM.broadcast_text.state
    data = await state.get_data()
    assert data["audience"] == "all"
    assert data["recipients"] == 0
    cb.answer.assert_awaited()
    cb.message.answer.assert_awaited()


async def test_audience_unknown_shows_alert(uow, session_factory):
    settings = _settings()
    actions = AdminActionsService(uow, settings, session_factory)
    state = _fsm(ADMIN_ID)
    cb = _callback("adm:bc:vip", ADMIN_ID)

    await admin_broadcast_audience(cb, state, settings, actions)

    assert cb.answer.await_args.kwargs.get("show_alert") is True
    assert await state.get_state() is None


async def test_audience_non_admin_denied(uow, session_factory):
    settings = _settings()
    actions = AdminActionsService(uow, settings, session_factory)
    state = _fsm(999)
    cb = _callback("adm:bc:all", 999)

    await admin_broadcast_audience(cb, state, settings, actions)

    assert cb.answer.await_args.kwargs.get("show_alert") is True
    assert await state.get_state() is None


async def test_preview_shows_send_button():
    state = _fsm(ADMIN_ID)
    await state.set_state(AdminFSM.broadcast_text)
    await state.update_data(audience="all", recipients=3)
    msg = _message(ADMIN_ID)
    msg.text = "Привет 👋"

    await admin_broadcast_preview(msg, state)

    assert msg.answer.await_count == 1
    kb = msg.answer.await_args.kwargs["reply_markup"]
    callbacks = [b.callback_data for row in kb.inline_keyboard for b in row]
    assert "adm:bcsend" in callbacks
    assert (await state.get_data())["broadcast_text"] == "Привет 👋"


async def test_preview_too_long_warns_and_keeps_state():
    state = _fsm(ADMIN_ID)
    msg = _message(ADMIN_ID)
    msg.text = "x" * 4001

    await admin_broadcast_preview(msg, state)

    assert "Слишком длинно" in msg.answer.await_args.args[0]
    assert (await state.get_data()).get("broadcast_text") is None


async def test_send_launches_background_and_confirms(uow, session_factory, monkeypatch):
    settings = _settings()
    actions = AdminActionsService(uow, settings, session_factory)
    state = _fsm(ADMIN_ID)
    await state.set_state(AdminFSM.broadcast_text)
    await state.update_data(broadcast_text="Привет", audience="all")

    scheduled = []

    def fake_create_task(coro):
        coro.close()  # не запускаем фоновую задачу и не оставляем корутину висеть
        task = MagicMock()
        scheduled.append(task)
        return task

    monkeypatch.setattr(di_admin.asyncio, "create_task", fake_create_task)

    cb = _callback("adm:bcsend", ADMIN_ID)
    await admin_broadcast_send(cb, state, settings, actions)

    assert scheduled  # фоновая рассылка поставлена
    assert cb.answer.await_args.args[0].startswith("🚀")
    assert "фоне" in cb.message.answer.await_args.args[0]
    assert await state.get_state() is None


async def test_send_without_text_shows_alert(uow, session_factory):
    settings = _settings()
    actions = AdminActionsService(uow, settings, session_factory)
    state = _fsm(ADMIN_ID)
    await state.set_state(AdminFSM.broadcast_text)
    await state.update_data(audience="all")  # текста нет
    cb = _callback("adm:bcsend", ADMIN_ID)

    await admin_broadcast_send(cb, state, settings, actions)

    assert cb.answer.await_args.kwargs.get("show_alert") is True
    assert "потерян" in cb.answer.await_args.args[0]
