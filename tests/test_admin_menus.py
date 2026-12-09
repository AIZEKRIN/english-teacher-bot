"""Тесты разделов меню админки (admin_callback dispatch).

Проверяем рендер секций: system/users/content/audit/scheduler/logs/premium/league/aimgr.
Реальные AdminService/AdminActionsService/ChampionsLeagueService + фейки для
PremiumService/AIManagementService.
"""
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from src.application.services.admin_actions_service import AdminActionsService
from src.application.services.admin_service import AdminService
from src.application.services.metrics_service import MetricsService
from src.infrastructure.config.settings import Settings
from src.presentation.handlers import admin as dp

pytestmark = pytest.mark.asyncio

ADMIN_ID = 1


def _settings() -> Settings:
    return Settings(bot_token="123456:TEST", _env_file=None, ADMIN_IDS=str(ADMIN_ID))


def _service(uow) -> AdminService:
    return AdminService(uow, MagicMock(), _settings())


def _actions(uow, settings, session_factory) -> AdminActionsService:
    return AdminActionsService(uow, settings, session_factory)


def _callback(data: str, user_id: int = ADMIN_ID) -> MagicMock:
    cb = MagicMock()
    cb.data = data
    cb.from_user = MagicMock(id=user_id)
    cb.answer = AsyncMock()
    cb.message = MagicMock()
    cb.message.answer = AsyncMock()
    cb.message.edit_text = AsyncMock()
    return cb


def _fsm() -> FSMContext:
    return FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=ADMIN_ID, user_id=ADMIN_ID))


def _fake_premium() -> MagicMock:
    svc = MagicMock()
    svc.stats = AsyncMock(return_value={"purchases": 3, "stars_earned": 900, "unique_buyers": 2})
    svc.get_price = AsyncMock(return_value=100)
    return svc


def _fake_ai_mgmt() -> MagicMock:
    svc = MagicMock()
    svc.status = AsyncMock(return_value={
        "key_masked": "sk-…abcd", "key_source": "db", "key_configured": True,
        "provider": "routerai", "enabled": True, "model": "openai/gpt-4o-mini", "model_source": "db",
    })
    return svc


async def _dispatch(uow, session_factory, data: str, *, premium=None, ai_mgmt=None):
    settings = _settings()
    cb = _callback(data)
    await dp.admin_callback(
        cb, _fsm(), settings, _service(uow),
        _actions(uow, settings, session_factory),
        premium or _fake_premium(), ai_mgmt or _fake_ai_mgmt(), uow,
        MetricsService(uow),
    )
    return cb


async def test_system_section(uow, session_factory):
    cb = await _dispatch(uow, session_factory, "admin:system")
    assert "Система" in cb.message.edit_text.await_args.args[0]


async def test_users_section(uow, session_factory):
    cb = await _dispatch(uow, session_factory, "admin:users")
    assert "Пользователи" in cb.message.edit_text.await_args.args[0]


async def test_content_section(uow, session_factory):
    cb = await _dispatch(uow, session_factory, "admin:content")
    assert "Контент" in cb.message.edit_text.await_args.args[0]


async def test_audit_section(uow, session_factory):
    cb = await _dispatch(uow, session_factory, "admin:audit")
    assert "Журнал" in cb.message.edit_text.await_args.args[0]


async def test_scheduler_section(uow, session_factory):
    cb = await _dispatch(uow, session_factory, "admin:scheduler")
    assert "Планировщик" in cb.message.edit_text.await_args.args[0]


async def test_premium_section(uow, session_factory):
    cb = await _dispatch(uow, session_factory, "admin:premium")
    text = cb.message.edit_text.await_args.args[0]
    assert "Premium" in text and "100" in text


async def test_league_section(uow, session_factory):
    cb = await _dispatch(uow, session_factory, "admin:league")
    assert "Лиги Чемпионов" in cb.message.edit_text.await_args.args[0]


async def test_aimgr_section(uow, session_factory):
    cb = await _dispatch(uow, session_factory, "admin:aimgr")
    assert "Управление ИИ" in cb.message.edit_text.await_args.args[0]


async def test_analytics_section(uow, session_factory):
    cb = await _dispatch(uow, session_factory, "admin:analytics")
    text = cb.message.edit_text.await_args.args[0]
    assert "Продуктовая аналитика" in text
    assert "DAU" in text and "за сутки" in text      # метрики пояснены словами
    assert "Воронка онбординга" in text


async def test_unknown_section_alerts(uow, session_factory):
    cb = await _dispatch(uow, session_factory, "admin:nope")
    assert cb.answer.await_args.kwargs.get("show_alert") is True


async def test_non_admin_denied(uow, session_factory):
    settings = _settings()
    cb = _callback("admin:system", user_id=999)
    await dp.admin_callback(cb, _fsm(), settings, _service(uow),
                            _actions(uow, settings, session_factory), _fake_premium(), _fake_ai_mgmt(),
                            uow, MetricsService(uow))
    assert cb.answer.await_args.kwargs.get("show_alert") is True
    cb.message.edit_text.assert_not_awaited()
