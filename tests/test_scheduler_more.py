"""Тесты планировщика (дополнение): плюрализация, Premium-expiry, напоминания, фабрика.

Дополняет test_scheduler.py. Задержки рассылки патчатся.
"""
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

from src.application.services.engagement_service import EngagementService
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
        "tournament_finish", "premium_expiry", "weekly_report", "daily_plan",
    } <= ids

    snapshot = sched.get_scheduler_snapshot()
    assert len(snapshot) == 8
    assert all({"id", "name", "next_run_time"} <= set(item) for item in snapshot)


# ─── План дня ───

def test_render_daily_plan_has_text_and_buttons():
    from types import SimpleNamespace

    plan = {
        "due_words": 3,
        "lesson": SimpleNamespace(id=7, title="Future plans", level="A2"),
        "quests": [
            SimpleNamespace(completed=False, current=1, target=5, description="Повтори 5 слов", reward_xp=15),
        ],
    }
    text, kb = sched._render_daily_plan(plan)
    assert "план на сегодня" in text
    assert "3" in text and "Future plans" in text
    callbacks = [b.callback_data for row in kb.inline_keyboard for b in row]
    assert {"vocab:review", "lesson:7", "pron:start"} <= set(callbacks)


def test_render_daily_plan_without_words_or_lesson():
    plan = {"due_words": 0, "lesson": None, "quests": []}
    text, kb = sched._render_daily_plan(plan)
    assert "Слова на сегодня повторены" in text
    callbacks = [b.callback_data for row in kb.inline_keyboard for b in row]
    assert "vocab:review" not in callbacks
    assert "pron:start" in callbacks


async def test_send_daily_plans_broadcasts(uow, user_service, session_factory, monkeypatch):
    monkeypatch.setattr(sched.asyncio, "sleep", AsyncMock())
    await user_service.register(100, "a", "A")
    bot = _bot()
    await sched.send_daily_plans(bot, session_factory, force_hour=8)

async def test_send_daily_plans_skips_wrong_hour(uow, user_service, session_factory, monkeypatch):
    monkeypatch.setattr(sched.asyncio, "sleep", AsyncMock())
    await user_service.register(100, "a", "A")
    bot = _bot()
    await sched.send_daily_plans(bot, session_factory, force_hour=9)  # дефолт 8 → пропуск
    assert bot.send_message.await_count == 0


async def test_send_daily_plans_dedups_same_day(uow, user_service, session_factory, monkeypatch):
    monkeypatch.setattr(sched.asyncio, "sleep", AsyncMock())
    await user_service.register(100, "a", "A")
    bot = _bot()
    await sched.send_daily_plans(bot, session_factory, force_hour=8)
    await sched.send_daily_plans(bot, session_factory, force_hour=8)  # дедуп: второй раз не шлём
    assert bot.send_message.await_count == 1


async def test_send_daily_plans_respects_optout(uow, user_service, session_factory, monkeypatch):
    monkeypatch.setattr(sched.asyncio, "sleep", AsyncMock())
    await user_service.register(100, "a", "A")
    await EngagementService(uow).set_plan_optout(100, True)
    bot = _bot()
    await sched.send_daily_plans(bot, session_factory, force_hour=8)
    assert bot.send_message.await_count == 0


async def test_send_daily_plans_respects_user_hour(uow, user_service, session_factory, monkeypatch):
    monkeypatch.setattr(sched.asyncio, "sleep", AsyncMock())
    await user_service.register(100, "a", "A")
    await EngagementService(uow).set_plan_hour(100, 12)
    bot = _bot()
    await sched.send_daily_plans(bot, session_factory, force_hour=8)   # не его час
    assert bot.send_message.await_count == 0
    await sched.send_daily_plans(bot, session_factory, force_hour=12)  # его час
    assert bot.send_message.await_count == 1

    assert bot.send_message.await_count == 1
