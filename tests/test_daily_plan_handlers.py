"""Хендлер-тесты «План дня»: рендер, обновление и настройки рассылки (отписка/час)."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.presentation.handlers import daily_plan as dp

pytestmark = pytest.mark.asyncio

USER_ID = 100


def _engagement(due_words: int = 0, lesson=None, quests=None, optout: bool = False, hour: int = 8) -> MagicMock:
    engine = MagicMock()
    engine.daily_plan = AsyncMock(return_value={
        "due_words": due_words, "lesson": lesson, "quests": quests or [],
    })
    engine.plan_preferences = AsyncMock(return_value={"optout": optout, "hour": hour})
    engine.set_plan_optout = AsyncMock()
    engine.set_plan_hour = AsyncMock()
    return engine


def _quest(desc: str = "Повтори 5 слов", current: int = 1, target: int = 5,
           reward: int = 20, completed: bool = False) -> SimpleNamespace:
    return SimpleNamespace(
        description=desc, current=current, target=target, reward_xp=reward, completed=completed,
    )


def _message(user_id: int = USER_ID) -> MagicMock:
    msg = MagicMock()
    msg.from_user = MagicMock(id=user_id)
    msg.answer = AsyncMock()
    return msg


def _callback(data: str = "plan:refresh", user_id: int = USER_ID) -> MagicMock:
    cb = MagicMock()
    cb.data = data
    cb.from_user = MagicMock(id=user_id)
    cb.answer = AsyncMock()
    cb.message = MagicMock()
    cb.message.edit_text = AsyncMock()
    cb.message.answer = AsyncMock()
    return cb


async def test_daily_plan_renders_words_lesson_quests():
    msg = _message()
    engagement = _engagement(
        due_words=3,
        lesson=SimpleNamespace(title="Reported speech", level="B2"),
        quests=[_quest()],
    )
    await dp.daily_plan(msg, engagement)
    text = msg.answer.await_args.args[0]
    assert "3" in text
    assert "Reported speech" in text
    assert "Повтори 5 слов" in text
    assert "08:00" in text  # время рассылки по умолчанию


async def test_daily_plan_when_words_reviewed():
    msg = _message()
    await dp.daily_plan(msg, _engagement(due_words=0))
    assert "Слова повторены" in msg.answer.await_args.args[0]


async def test_daily_plan_shows_optout_state():
    msg = _message()
    await dp.daily_plan(msg, _engagement(optout=True))
    assert "отключена" in msg.answer.await_args.args[0]


async def test_daily_plan_refresh_edits_message():
    cb = _callback("plan:refresh")
    await dp.daily_plan_refresh(cb, _engagement(due_words=2))
    cb.answer.assert_awaited()
    cb.message.edit_text.assert_awaited()


async def test_plan_optout_callback():
    cb = _callback("plan:optout")
    eng = _engagement(optout=True)
    await dp.plan_optout(cb, eng)
    eng.set_plan_optout.assert_awaited_with(USER_ID, True)
    cb.message.edit_text.assert_awaited()


async def test_plan_optin_callback():
    cb = _callback("plan:optin")
    eng = _engagement(optout=False)
    await dp.plan_optin(cb, eng)
    eng.set_plan_optout.assert_awaited_with(USER_ID, False)


async def test_plan_set_hour_callback():
    cb = _callback("plan:hour:12")
    eng = _engagement()
    await dp.plan_set_hour(cb, eng)
    eng.set_plan_hour.assert_awaited_with(USER_ID, 12)
    cb.message.edit_text.assert_awaited()


async def test_plan_set_hour_ignores_bad_value():
    cb = _callback("plan:hour:x")
    eng = _engagement()
    await dp.plan_set_hour(cb, eng)
    eng.set_plan_hour.assert_not_awaited()
    cb.answer.assert_awaited()
