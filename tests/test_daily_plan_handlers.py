"""Хендлер-тесты «План дня»: рендер слов/урока/квестов и обновление.

Хендлеры вызываются напрямую с подменным EngagementService (без БД).
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.presentation.handlers import daily_plan as dp

pytestmark = pytest.mark.asyncio

USER_ID = 100


def _engagement(due_words: int = 0, lesson=None, quests=None) -> MagicMock:
    engine = MagicMock()
    engine.daily_plan = AsyncMock(return_value={
        "due_words": due_words, "lesson": lesson, "quests": quests or [],
    })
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


async def test_daily_plan_when_words_reviewed():
    msg = _message()
    await dp.daily_plan(msg, _engagement(due_words=0))
    assert "Слова повторены" in msg.answer.await_args.args[0]


async def test_daily_plan_refresh_edits_message():
    cb = MagicMock()
    cb.from_user = MagicMock(id=USER_ID)
    cb.answer = AsyncMock()
    cb.message = MagicMock()
    cb.message.edit_text = AsyncMock()
    await dp.daily_plan_refresh(cb, _engagement(due_words=2))
    cb.answer.assert_awaited()
    cb.message.edit_text.assert_awaited()
