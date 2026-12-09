"""Хендлер-тесты /start: онбординг-хук, реферал и триал Premium.

Вызываем `cmd_start` напрямую с реальными сервисами на in-memory БД и
фейковым Message (answer / bot.send_message подменены).
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.application.services import AssessmentService, UserService
from src.application.services.assessment_service import PlacementResult
from src.application.services.engagement_service import EngagementService
from src.presentation.handlers.base import cmd_help, cmd_start

pytestmark = pytest.mark.asyncio


def _message(user_id: int = 100, username: str | None = "alice", full_name: str = "Alice") -> MagicMock:
    msg = MagicMock()
    msg.from_user = SimpleNamespace(id=user_id, username=username, full_name=full_name)
    msg.answer = AsyncMock()
    msg.bot = MagicMock()
    msg.bot.send_message = AsyncMock()
    return msg


def _command(args: str = "") -> SimpleNamespace:
    return SimpleNamespace(args=args)


def _callback_data(markup) -> list[str]:
    return [b.callback_data for row in markup.inline_keyboard for b in row]


async def test_start_new_user_shows_demo_hook(uow):
    msg = _message()
    await cmd_start(msg, _command(), UserService(uow), AssessmentService(uow), EngagementService(uow))
    text = msg.answer.await_args.args[0]
    assert "Привет" in text
    assert "Premium" in text  # триал новичку
    assert "ob:demo" in _callback_data(msg.answer.await_args.kwargs["reply_markup"])


async def test_start_existing_user_shows_level(uow):
    users = UserService(uow)
    assessment = AssessmentService(uow)
    await users.register(100, "alice", "Alice")
    await assessment.save_result(100, PlacementResult("B1", 8, 12, 70, {"grammar": 80}))

    msg = _message()
    await cmd_start(msg, _command(), users, assessment, EngagementService(uow))
    texts = [c.args[0] for c in msg.answer.await_args_list]
    assert any("B1" in t for t in texts)


async def test_start_referral_notifies_referrer(uow):
    users = UserService(uow)
    await users.register(200, "ref", "Referrer")  # пригласивший существует

    msg = _message(user_id=100)
    await cmd_start(msg, _command("ref_200"), users, AssessmentService(uow), EngagementService(uow))

    msg.bot.send_message.assert_awaited()  # пригласивший уведомлён


async def test_help_lists_commands():
    msg = _message()
    await cmd_help(msg)
    text = msg.answer.await_args.args[0]
    assert "/start" in text and "/help" in text
