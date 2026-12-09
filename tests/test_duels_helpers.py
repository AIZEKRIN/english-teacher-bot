"""Тесты хелперов дуэлей: начисление XP (_award_duel_xp) и анонс итогов (_announce_results)."""
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.application.unit_of_work import UnitOfWork
from src.presentation.handlers import duels as di_duels

pytestmark = pytest.mark.asyncio


async def _xp(session_factory, user_id: int) -> int:
    async with session_factory() as session:
        return (await UnitOfWork(session).users.get_by_telegram_id(user_id)).xp


async def test_award_duel_xp_winner_and_loser(session_factory, user_service):
    await user_service.register(1, "a", "A")
    await user_service.register(2, "b", "B")

    async with session_factory() as session:
        await di_duels._award_duel_xp(session, {"winner_id": 1, "player1_id": 1, "player2_id": 2})

    assert await _xp(session_factory, 1) == 50
    assert await _xp(session_factory, 2) == 10


async def test_award_duel_xp_draw_gives_both(session_factory, user_service):
    await user_service.register(1, "a", "A")
    await user_service.register(2, "b", "B")

    async with session_factory() as session:
        await di_duels._award_duel_xp(session, {"winner_id": None, "player1_id": 1, "player2_id": 2})

    assert await _xp(session_factory, 1) == 25
    assert await _xp(session_factory, 2) == 25


async def test_announce_results_winner():
    bot = MagicMock()
    bot.send_message = AsyncMock()
    await di_duels._announce_results(bot, {
        "player1_id": 1, "player2_id": 2, "winner_id": 1, "p1_score": 3, "p2_score": 1,
    })
    assert bot.send_message.await_count == 2  # победителю и проигравшему


async def test_announce_results_draw():
    bot = MagicMock()
    bot.send_message = AsyncMock()
    await di_duels._announce_results(bot, {
        "player1_id": 1, "player2_id": 2, "winner_id": None, "p1_score": 1, "p2_score": 1,
    })
    assert bot.send_message.await_count == 2
