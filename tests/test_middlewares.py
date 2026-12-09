"""Тесты middleware: rate limit, ретраи сети, логирование, перехват ошибок.

Middleware — обычные async-callable: вызываем напрямую с фейковыми событиями
`__call__(handler, event, data)`. Это самый «дорогой» непокрытый слой
(reliability): он глотает исключения, ограничивает нагрузку и шлёт алерты.
"""
import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.exceptions import TelegramNetworkError
from aiogram.types import CallbackQuery, Chat, Message, Update, User

from src.presentation.middlewares import rate_limit as rl
from src.presentation.middlewares.logging_middleware import LoggingMiddleware
from src.presentation.middlewares.network_retry import NetworkRetryMiddleware
from src.presentation.middlewares.rate_limit import RateLimitMiddleware

pytestmark = pytest.mark.asyncio

USER_ID = 100


def _user(user_id: int = USER_ID) -> User:
    return User(id=user_id, is_bot=False, first_name="U")


def _message(user_id: int = USER_ID, text: str = "hi", with_user: bool = True) -> Message:
    return Message(
        message_id=1,
        date=datetime.datetime.now(),
        chat=Chat(id=user_id, type="private"),
        from_user=_user(user_id) if with_user else None,
        text=text,
    )


def _callback(user_id: int = USER_ID, data: str = "d") -> CallbackQuery:
    return CallbackQuery(
        id="1", from_user=_user(user_id), chat_instance="ci",
        data=data, message=_message(user_id),
    )


def _net_error() -> TelegramNetworkError:
    # aiogram требует method/message (в __str__ читает self.message).
    return TelegramNetworkError(method=MagicMock(), message="network down")


def _handler(calls: list) -> AsyncMock:
    async def handler(event, data):
        calls.append(1)
        return "ok"
    return handler


# ─── RateLimitMiddleware ───

async def test_rate_limit_allows_under_limit(monkeypatch):
    monkeypatch.setattr(Message, "answer", AsyncMock())
    calls = []
    mw = RateLimitMiddleware(limit_per_minute=5)
    for _ in range(5):
        assert await mw(_handler(calls), _message(), {}) == "ok"
    assert len(calls) == 5


async def test_rate_limit_blocks_over_limit(monkeypatch):
    answer = AsyncMock()
    monkeypatch.setattr(Message, "answer", answer)
    calls = []
    mw = RateLimitMiddleware(limit_per_minute=2)
    handler = _handler(calls)
    await mw(handler, _message(), {})
    await mw(handler, _message(), {})
    result = await mw(handler, _message(), {})  # 3-й — блок
    assert result is None
    assert len(calls) == 2  # хендлер не вызван для заблокированного
    assert answer.await_count == 1  # пользователю отправлено предупреждение


async def test_rate_limit_callback_alert(monkeypatch):
    answer = AsyncMock()
    monkeypatch.setattr(CallbackQuery, "answer", answer)
    calls = []
    mw = RateLimitMiddleware(limit_per_minute=1)
    handler = _handler(calls)
    await mw(handler, _callback(), {})
    assert await mw(handler, _callback(), {}) is None
    assert answer.await_args.kwargs.get("show_alert") is True


async def test_rate_limit_admin_bypassed(monkeypatch):
    monkeypatch.setattr(Message, "answer", AsyncMock())
    calls = []
    mw = RateLimitMiddleware(limit_per_minute=1, admin_ids=[USER_ID])
    handler = _handler(calls)
    for _ in range(10):
        assert await mw(handler, _message(), {}) == "ok"
    assert len(calls) == 10


async def test_rate_limit_no_user_bypassed(monkeypatch):
    monkeypatch.setattr(Message, "answer", AsyncMock())
    calls = []
    mw = RateLimitMiddleware(limit_per_minute=1)
    handler = _handler(calls)
    for _ in range(5):
        assert await mw(handler, _message(with_user=False), {}) == "ok"
    assert len(calls) == 5


async def test_rate_limit_window_expires(monkeypatch):
    monkeypatch.setattr(Message, "answer", AsyncMock())
    clock = {"v": 0.0}
    monkeypatch.setattr(rl.time, "monotonic", lambda: clock["v"])
    calls = []
    mw = RateLimitMiddleware(limit_per_minute=2)
    handler = _handler(calls)
    await mw(handler, _message(), {})
    await mw(handler, _message(), {})
    assert await mw(handler, _message(), {}) is None  # блок
    clock["v"] = 61.0  # окно протухло
    assert await mw(handler, _message(), {}) == "ok"


# ─── NetworkRetryMiddleware ───

async def test_network_retry_recovers(monkeypatch):
    monkeypatch.setattr(Message, "answer", AsyncMock())
    attempts = {"n": 0}

    async def handler(event, data):
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise _net_error()
        return "ok"

    mw = NetworkRetryMiddleware(max_retries=3, base_delay=0.0)
    assert await mw(handler, _message(), {}) == "ok"
    assert attempts["n"] == 2  # ретрай после сетевой ошибки


async def test_network_retry_exhausted_notifies(monkeypatch):
    bot = MagicMock()
    bot.send_message = AsyncMock()

    async def handler(event, data):
        raise _net_error()

    mw = NetworkRetryMiddleware(max_retries=2, base_delay=0.0)
    event = Update(update_id=1, message=_message())
    result = await mw(handler, event, {"bot": bot})
    assert result is None  # после исчерпания — None, бот жив
    bot.send_message.assert_awaited()  # пользователю сообщение о связи


async def test_network_retry_skips_non_network_errors():
    async def handler(event, data):
        raise ValueError("boom")

    mw = NetworkRetryMiddleware(max_retries=3, base_delay=0.0)
    with pytest.raises(ValueError):
        await mw(handler, _message(), {})


# ─── LoggingMiddleware ───

async def test_logging_returns_result_and_propagates():
    calls = []
    mw = LoggingMiddleware()
    assert await mw(_handler(calls), Update(update_id=1, message=_message()), {}) == "ok"
    assert calls == [1]

    async def boom(event, data):
        raise RuntimeError("x")

    with pytest.raises(RuntimeError):
        await mw(boom, Update(update_id=2, message=_message()), {})


# ─── GlobalErrorMiddleware ───

def _error_mw():
    from src.infrastructure import alerts
    from src.presentation.middlewares.error_handler import GlobalErrorMiddleware

    alerts._last_sent.clear()  # сброс троттлинга алертов между тестами
    return GlobalErrorMiddleware(admin_ids=[1])


async def test_error_middleware_swallows_and_notifies_admin(monkeypatch):
    answer = AsyncMock()
    monkeypatch.setattr(Message, "answer", answer)
    bot = MagicMock()
    bot.send_message = AsyncMock()

    async def boom(event, data):
        raise ValueError("kaboom")

    result = await _error_mw()(boom, _message(), {"bot": bot})
    assert result is None  # исключение проглочено — бот продолжает работать
    assert answer.await_count == 1  # пользователю — вежливое сообщение
    bot.send_message.assert_awaited()  # админу — алерт с ошибкой


async def test_error_middleware_callback_path(monkeypatch):
    answer = AsyncMock()
    monkeypatch.setattr(CallbackQuery, "answer", answer)

    async def boom(event, data):
        raise RuntimeError("x")

    result = await _error_mw()(boom, _callback(), {})
    assert result is None
    assert answer.await_args.kwargs.get("show_alert") is True


async def test_error_middleware_without_admins_still_safe(monkeypatch):
    from src.presentation.middlewares.error_handler import GlobalErrorMiddleware

    answer = AsyncMock()
    monkeypatch.setattr(Message, "answer", answer)

    async def boom(event, data):
        raise RuntimeError("x")

    result = await GlobalErrorMiddleware()(boom, _message(), {})  # без админов
    assert result is None
    assert answer.await_count == 1
