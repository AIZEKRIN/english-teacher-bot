"""Хендлер-тесты админ-панели (деньги и права): поиск юзера, XP, Premium, бан.

Вызываем хендлеры напрямую с реальным AdminService/AdminActionsService на
in-memory БД и администратором из ADMIN_IDS. Фейковые Message/CallbackQuery.
"""
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from src.application.services.admin_actions_service import AdminActionsService
from src.application.services.admin_service import AdminService
from src.application.services.metrics_service import MetricsService
from src.application.unit_of_work import UnitOfWork
from src.infrastructure.config.settings import Settings
from src.presentation.handlers import admin as dp
from src.presentation.handlers.admin import AdminFSM

pytestmark = pytest.mark.asyncio

ADMIN_ID, TARGET_ID = 1, 100


def _settings() -> Settings:
    return Settings(bot_token="123456:TEST", _env_file=None, ADMIN_IDS=str(ADMIN_ID))


def _admin_service(uow) -> AdminService:
    return AdminService(uow, MagicMock(), _settings())


def _actions(uow, settings, session_factory) -> AdminActionsService:
    return AdminActionsService(uow, settings, session_factory)


def _message(text: str = "", user_id: int = ADMIN_ID) -> MagicMock:
    msg = MagicMock()
    msg.from_user = MagicMock(id=user_id)
    msg.text = text
    msg.answer = AsyncMock()
    return msg


def _callback(data: str, user_id: int = ADMIN_ID) -> MagicMock:
    cb = MagicMock()
    cb.data = data
    cb.from_user = MagicMock(id=user_id)
    cb.answer = AsyncMock()
    cb.message = MagicMock()
    cb.message.answer = AsyncMock()
    cb.message.edit_text = AsyncMock()
    return cb


def _fsm(user_id: int = ADMIN_ID) -> FSMContext:
    return FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=user_id, user_id=user_id))


# ─── FSM поиска пользователя ───

async def test_user_search_invalid_id_warns(uow):
    state = _fsm()
    msg = _message(text="abc")
    await dp.admin_user_search(msg, state, _admin_service(uow))
    assert "Telegram ID" in msg.answer.await_args.args[0]


async def test_user_search_shows_card(uow, user_service):
    await user_service.register(TARGET_ID, "alice", "Alice")
    state = _fsm()
    msg = _message(text=str(TARGET_ID))
    await dp.admin_user_search(msg, state, _admin_service(uow))
    assert await state.get_state() is None
    assert msg.answer.await_args.kwargs.get("reply_markup") is not None


# ─── Начисление XP ───

async def test_xp_apply_awards_to_target(uow, user_service, session_factory):
    await user_service.register(TARGET_ID, "u", "U")
    settings = _settings()
    state = _fsm()
    await state.set_state(AdminFSM.xp_amount)
    await state.update_data(target_user_id=TARGET_ID)
    msg = _message(text="50")
    await dp.admin_xp_apply(msg, state, _admin_service(uow), _actions(uow, settings, session_factory))

    assert any("Начислено" in c.args[0] for c in msg.answer.await_args_list)
    async with session_factory() as session:
        assert (await UnitOfWork(session).users.get_by_telegram_id(TARGET_ID)).xp == 50


async def test_xp_apply_rejects_non_number(uow, user_service, session_factory):
    state = _fsm()
    await state.set_state(AdminFSM.xp_amount)
    await state.update_data(target_user_id=TARGET_ID)
    msg = _message(text="abc")
    await dp.admin_xp_apply(msg, state, _admin_service(uow), _actions(uow, _settings(), session_factory))
    assert "целое число" in msg.answer.await_args.args[0]


# ─── Выдача Premium ───

async def test_grant_apply_activates_premium(uow, user_service, session_factory):
    await user_service.register(TARGET_ID, "u", "U")
    settings = _settings()
    state = _fsm()
    await state.set_state(AdminFSM.premium_days)
    await state.update_data(target_user_id=TARGET_ID)
    msg = _message(text="30")
    await dp.admin_grant_apply(msg, state, _admin_service(uow), _actions(uow, settings, session_factory))

    assert any("Premium выдан" in c.args[0] for c in msg.answer.await_args_list)
    async with session_factory() as session:
        assert (await UnitOfWork(session).users.get_by_telegram_id(TARGET_ID)).is_premium


async def test_grant_apply_rejects_non_number(uow, user_service, session_factory):
    state = _fsm()
    await state.set_state(AdminFSM.premium_days)
    await state.update_data(target_user_id=TARGET_ID)
    msg = _message(text="abc")
    await dp.admin_grant_apply(msg, state, _admin_service(uow), _actions(uow, _settings(), session_factory))
    assert "число дней" in msg.answer.await_args.args[0]


# ─── Отмена ввода ───

async def test_cancel_input_clears_state():
    state = _fsm()
    await state.set_state(AdminFSM.xp_amount)
    msg = _message()
    await dp.admin_cancel_input(msg, state)
    assert await state.get_state() is None
    assert "отменён" in msg.answer.await_args.args[0]


# ─── Бан / разбан ───

async def test_ban_toggle_bans_target(uow, user_service, session_factory):
    await user_service.register(TARGET_ID, "victim", "Victim")
    settings = _settings()
    cb = _callback(f"adm:ban:{TARGET_ID}")
    await dp.admin_ban_toggle(cb, settings, _admin_service(uow), _actions(uow, settings, session_factory))

    assert cb.answer.await_args.args[0].startswith("🚫")
    cb.message.edit_text.assert_awaited()  # карточка обновлена
    async with session_factory() as session:
        assert (await UnitOfWork(session).users.get_by_telegram_id(TARGET_ID)).is_banned


async def test_ban_toggle_non_admin_denied(uow, session_factory):
    settings = _settings()
    cb = _callback(f"adm:ban:{TARGET_ID}", user_id=999)  # не админ
    await dp.admin_ban_toggle(cb, settings, _admin_service(uow), _actions(uow, settings, session_factory))
    assert cb.answer.await_args.kwargs.get("show_alert") is True
    cb.message.edit_text.assert_not_awaited()


# ─── Диспетчер меню ───

async def test_admin_callback_home_renders(uow, user_service, session_factory):
    settings = _settings()
    cb = _callback("admin:home")
    state = _fsm()
    await dp.admin_callback(
        cb, state, settings, _admin_service(uow),
        _actions(uow, settings, session_factory), MagicMock(), MagicMock(), uow,
        MetricsService(uow),
    )
    cb.message.edit_text.assert_awaited()
    assert "Админ-панель" in cb.message.edit_text.await_args.args[0]

