"""Тесты точки входа: определение прокси-ошибок, Telegram-сессия, ретрай старта.

`main()` целиком не тестируем (реальный polling), но его чистые хелперы — да.
"""
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.exceptions import TelegramNetworkError

from src import main


def test_is_proxy_error_variants():
    assert main._is_proxy_error(ConnectionRefusedError()) is True
    assert main._is_proxy_error(RuntimeError("proxy is down")) is True
    assert main._is_proxy_error(RuntimeError("127.0.0.1 refused")) is True
    assert main._is_proxy_error(RuntimeError("totally unrelated")) is False


def test_build_session_direct_and_proxy():
    assert isinstance(main._build_session(None), AiohttpSession)
    assert isinstance(main._build_session("socks5://127.0.0.1:7890"), AiohttpSession)


async def test_start_with_retry_recovers(monkeypatch):
    monkeypatch.setattr(main.asyncio, "sleep", AsyncMock())
    bot = MagicMock()
    dp = MagicMock()
    dp.start_polling = AsyncMock(side_effect=[TelegramNetworkError(method=MagicMock(), message="net"), None])

    await main._start_with_retry(bot, dp, max_attempts=3)
    assert dp.start_polling.await_count == 2  # упал один раз, потом успех


async def test_start_with_retry_gives_up(monkeypatch):
    monkeypatch.setattr(main.asyncio, "sleep", AsyncMock())
    bot = MagicMock()
    dp = MagicMock()
    dp.start_polling = AsyncMock(side_effect=TelegramNetworkError(method=MagicMock(), message="net"))

    with pytest.raises(TelegramNetworkError):
        await main._start_with_retry(bot, dp, max_attempts=2)
    assert dp.start_polling.await_count == 2
