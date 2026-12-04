"""Регрессионный тест: бот не должен «глохнуть» из-за root-фильтров админки.

История бага: IsAdmin объявлял Settings параметром, но aiogram проверяет
root-фильтры роутера ДО инъекции dishka → TypeError обрывал обработку ВСЕХ
апдейтов (включая /start у обычных пользователей). Тест гоняет реальный
Dispatcher.propagate_event с DI, как в проде.
"""

import datetime

import pytest
from aiogram import Bot, Dispatcher, Router
from aiogram.types import Chat, Message, User
from dishka.integrations.aiogram import setup_dishka

from src.infrastructure.config.settings import Settings
from src.infrastructure.di.container import build_container
from src.presentation.filters import IsAdmin

pytestmark = pytest.mark.asyncio


def _message(user_id: int, text: str = "hi") -> Message:
    return Message(
        message_id=1,
        date=datetime.datetime.now(),
        chat=Chat(id=user_id, type="private"),
        from_user=User(id=user_id, is_bot=False, first_name="U"),
        text=text,
    )


async def _build_dp(settings: Settings):
    container = build_container(settings=settings)
    dp = Dispatcher()
    admin_router = Router(name="admin")
    admin_router.message.filter(IsAdmin())
    admin_router.callback_query.filter(IsAdmin())

    @admin_router.message()
    async def admin_any(message):
        return "admin"

    base_router = Router(name="base")

    @base_router.message()
    async def base_any(message):
        return "base"

    # Порядок как в проде: админ-роутер первый.
    dp.include_router(admin_router)
    dp.include_router(base_router)
    setup_dishka(container=container, router=dp, auto_inject=True)
    await dp.emit_startup()
    return dp, container


async def test_regular_user_reaches_base_router():
    """Обычный юзер: админ-фильтр отклоняет БЕЗ исключения, апдейт доходит до base."""
    settings = Settings(bot_token="123456:TEST", _env_file=None, ADMIN_IDS="1")
    dp, container = await _build_dp(settings)
    bot = Bot(token="123456:TEST")
    try:
        result = await dp.propagate_event(update_type="message", event=_message(999), bot=bot)
        assert result == "base"
    finally:
        await bot.session.close()
        await container.close()


async def test_admin_reaches_admin_router():
    settings = Settings(bot_token="123456:TEST", _env_file=None, ADMIN_IDS="1")
    dp, container = await _build_dp(settings)
    bot = Bot(token="123456:TEST")
    try:
        result = await dp.propagate_event(update_type="message", event=_message(1), bot=bot)
        assert result == "admin"
    finally:
        await bot.session.close()
        await container.close()


async def test_is_admin_fail_closed_without_container():
    """Без DI-контекста фильтр отказывает, а не падает."""
    filt = IsAdmin()
    assert await filt(_message(1)) is False
