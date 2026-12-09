"""Тесты планировщика (дополнение): плюрализация, Premium-expiry, напоминания, фабрика.

Дополняет test_scheduler.py. Задержки рассылки патчатся.
"""
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

from src.infrastructure.db.models.vocabulary_orm import VocabularyWordORM
from src.infrastructure.scheduler import scheduler as sched


def _bot() -> MagicMock:
    bot = MagicMock()
    bot.send_message = AsyncMock()
    return bot


async def _seed_due_word(uow, user_id: int = 100) -> int:
    async with uow:
        obj = VocabularyWordORM(user_id=user_id, word="cat", translation="кот", context=None,
                                next_review=datetime.now() - timedelta(days=1))
        uow._session.add(obj)
        await uow._session.flush()
        return obj.id


# ─── Плюрализация ───

def test_plural_words():
    assert sched._plural_words(1) == "слово"
    assert sched._plural_words(2) == "слова"
    assert sched._plural_words(5) == "слов"
    assert sched._plural_words(11) == "слов"
    assert sched._plural_words(21) == "слово"


# ─── Premium истекает ───

async def test_notify_premium_expiring_sends_and_dedups(uow, user_service, session_factory, monkeypatch):
    monkeypatch.setattr(sched.asyncio, "sleep", AsyncMock())
    await user_service.register(100, "u", "U")
    async with uow:
        user = await uow.users.get_by_telegram_id(100)
        user.is_premium = True
        user.premium_until = (datetime.now(UTC) + timedelta(hours=12)).replace(tzinfo=None)

    bot = _bot()
    await sched.notify_premium_expiring(bot, session_factory)
    assert bot.send_message.await_count == 1

    await sched.notify_premium_expiring(bot, session_factory)  # дедуп по app_settings
    assert bot.send_message.await_count == 1


# ─── Напоминания о повторении ───

async def test_review_reminders_sends_for_due_words(uow, session_factory, monkeypatch):
    monkeypatch.setattr(sched.asyncio, "sleep", AsyncMock())
    await _seed_due_word(uow, 100)
    bot = _bot()
    await sched.send_review_reminders(bot, session_factory)
    assert bot.send_message.await_count == 1


# ─── Фабрика планировщика ───

def test_create_scheduler_registers_jobs_and_snapshot():
    scheduler = sched.create_scheduler(MagicMock(), MagicMock())
    ids = {job.id for job in scheduler.get_jobs()}
    assert {
        "daily_word", "duel_recovery", "review_reminders", "reactivation",
        "tournament_finish", "premium_expiry", "weekly_report",
    } <= ids

    snapshot = sched.get_scheduler_snapshot()
    assert len(snapshot) == 7
    assert all({"id", "name", "next_run_time"} <= set(item) for item in snapshot)
