"""Тесты планировщика: слово дня, троттлинг-ретрай, рассылки и призы турниров.

Задачи — обычные async-функции `(bot, session_factory)`: вызываем напрямую с
поддельным ботом и реальной in-memory БД. Задержки рассылки патчим, чтобы
тесты были быстрыми и детерминированными.
"""
import datetime
from unittest.mock import AsyncMock, MagicMock

from aiogram.exceptions import TelegramRetryAfter

from src.application.unit_of_work import UnitOfWork
from src.infrastructure.scheduler import scheduler as sched


def _bot() -> MagicMock:
    bot = MagicMock()
    bot.send_message = AsyncMock()
    return bot


def _retry_after(seconds: int = 1) -> TelegramRetryAfter:
    return TelegramRetryAfter(method=MagicMock(), message="flood", retry_after=seconds)


# ─── Слово дня ───

def test_daily_word_is_from_list_and_renders():
    word = sched._daily_word()
    assert word in sched.WORDS_OF_THE_DAY
    text = sched._render_daily_word()
    assert word["word"] in text
    assert word["translation"] in text
    assert "Слово дня" in text


# ─── Троттлинг/ретрай отправки ───

async def test_send_throttled_retries_on_flood(monkeypatch):
    monkeypatch.setattr(sched.asyncio, "sleep", AsyncMock())
    bot = MagicMock()
    calls = {"n": 0}

    async def send_message(uid, text, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise _retry_after(1)

    bot.send_message = send_message
    await sched._send_throttled(bot, 1, "hi", parse_mode="HTML")
    assert calls["n"] == 2  # первый упал на flood, второй прошёл


# ─── Слово дня всем ───

async def test_send_daily_word_broadcasts_to_all(uow, user_service, session_factory, monkeypatch):
    monkeypatch.setattr(sched.asyncio, "sleep", AsyncMock())
    await user_service.register(100, "a", "A")
    await user_service.register(200, "b", "B")
    bot = _bot()
    await sched.send_daily_word(bot, session_factory)
    assert bot.send_message.await_count == 2


# ─── Реактивация спящих ───

async def test_reactivation_sends_then_respects_antispam(uow, user_service, session_factory, monkeypatch):
    monkeypatch.setattr(sched.asyncio, "sleep", AsyncMock())
    await user_service.register(100, "sleepy", "Sleepy")
    async with uow:
        user = await uow.users.get_by_telegram_id(100)
        user.last_activity = datetime.datetime.now() - datetime.timedelta(days=5)  # «спит»

    bot = _bot()
    await sched.send_reactivation(bot, session_factory)
    assert bot.send_message.await_count == 1  # разбудили

    await sched.send_reactivation(bot, session_factory)
    assert bot.send_message.await_count == 1  # антиспам: повторно не шлём (<4 дней)


# ─── Призы турнира ───

async def test_finish_tournaments_awards_winner(uow, user_service, session_factory, monkeypatch):
    monkeypatch.setattr(sched.asyncio, "sleep", AsyncMock())
    await user_service.register(100, "champ", "Champ")
    await user_service.register(200, "other", "Other")

    from src.application.services.tournament_service import TournamentService

    svc = TournamentService(uow)
    await svc.get_view(100)
    await svc.add_score(100, 300)
    await svc.add_score(200, 100)
    async with uow:
        tournament = await uow.tournaments.get_active()
        tournament.end_date = (datetime.datetime.now(datetime.UTC) - datetime.timedelta(hours=1)).replace(tzinfo=None)

    bot = _bot()
    await sched.finish_tournaments(bot, session_factory)

    assert bot.send_message.await_count >= 1  # победителю (и участнику) — уведомления
    async with session_factory() as session:
        winner = await UnitOfWork(session).users.get_by_telegram_id(100)
    assert winner.xp > 0  # награда турнира начислена

