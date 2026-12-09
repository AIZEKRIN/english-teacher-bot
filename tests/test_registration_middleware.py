"""Тест RegistrationMiddleware: авто-регистрация пользователя + стрик.

Middleware создаёт пользователя и обновляет стрик при любом сообщении.
Проверяем на реальной in-memory БД (фикстура session_factory).
"""
import datetime

import pytest
from aiogram.types import CallbackQuery, Chat, Message, User

from src.application.unit_of_work import UnitOfWork
from src.presentation.middlewares.registration import RegistrationMiddleware

pytestmark = pytest.mark.asyncio

USER_ID = 100


def _message(user_id: int = USER_ID, username: str | None = "alice", with_user: bool = True) -> Message:
    from_user = None
    if with_user:
        from_user = User(id=user_id, is_bot=False, first_name="Alice", username=username)
    return Message(
        message_id=1,
        date=datetime.datetime.now(),
        chat=Chat(id=user_id, type="private"),
        from_user=from_user,
        text="hi",
    )


def _callback(user_id: int = USER_ID) -> CallbackQuery:
    return CallbackQuery(
        id="1", from_user=User(id=user_id, is_bot=False, first_name="Alice"),
        chat_instance="ci", data="d",
    )


async def _handler_ok(calls: list):
    async def handler(event, data):
        calls.append(1)
        return "ok"
    return handler


async def test_registration_creates_user_and_sets_streak(session_factory):
    mw = RegistrationMiddleware(session_factory)
    calls = []
    assert await mw(await _handler_ok(calls), _message(), {}) == "ok"
    assert calls == [1]

    async with session_factory() as session:
        user = await UnitOfWork(session).users.get_by_telegram_id(USER_ID)
    assert user is not None
    assert user.username == "alice"
    assert user.streak == 1  # touch() проставил первый день стрика


async def test_registration_ignores_callback(session_factory):
    mw = RegistrationMiddleware(session_factory)
    calls = []
    assert await mw(await _handler_ok(calls), _callback(), {}) == "ok"
    assert calls == [1]
    async with session_factory() as session:
        assert await UnitOfWork(session).users.get_by_telegram_id(USER_ID) is None


async def test_registration_skips_message_without_user(session_factory):
    mw = RegistrationMiddleware(session_factory)
    calls = []
    assert await mw(await _handler_ok(calls), _message(with_user=False), {}) == "ok"
    assert calls == [1]
    async with session_factory() as session:
        assert await UnitOfWork(session).users.get_by_telegram_id(USER_ID) is None
