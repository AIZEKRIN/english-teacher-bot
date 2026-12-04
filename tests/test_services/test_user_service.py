"""Тесты UserService: регистрация, стрик, XP, ранги, достижения."""
from datetime import UTC, datetime, timedelta

import pytest

from src.domain.ranks import get_rank_by_xp


pytestmark = pytest.mark.asyncio


# ═══════════════════════════════════════════════
# Регистрация
# ═══════════════════════════════════════════════
async def test_register_creates_user(user_service):
    await user_service.register(100, "alice", "Alice A.")
    user = await user_service.get_user(100)
    assert user is not None
    assert user.user_id == 100
    assert user.username == "alice"
    assert user.xp == 0
    # get_or_create сразу открывает стрик=1 (первый заход = день 1)
    assert user.streak == 1


async def test_register_twice_returns_same(user_service):
    await user_service.register(100, "alice", "Alice A.")
    await user_service.register(100, "alice_renamed", "Alice B.")
    user = await user_service.get_user(100)
    # get_or_create не должен перезаписывать существующего
    assert user.username == "alice"


# ═══════════════════════════════════════════════
# Стрик (touch)
# ═══════════════════════════════════════════════
async def test_touch_first_time_sets_streak_1(user_service):
    await user_service.register(100, "u", "U")
    result = await user_service.touch(100)
    assert result is not None
    assert result.streak == 1
    assert result.max_streak == 1
    assert result.streak_broken is False


async def test_touch_same_day_does_not_grow(user_service, uow, session):
    await user_service.register(100, "u", "U")
    await user_service.touch(100)  # streak=1
    result = await user_service.touch(100)  # тот же день
    assert result.streak == 1


async def test_touch_next_day_increments(user_service, uow, session):
    await user_service.register(100, "u", "U")
    await user_service.touch(100)  # streak=1
    # Сдвигаем last_activity на вчера (UTC — как хранит репозиторий;
    # naive local time давал сдвиг даты на границе суток 00:00–03:00 МСК)
    user = await uow.users.get_by_telegram_id(100)
    user.last_activity = datetime.now(UTC) - timedelta(days=1)
    await session.commit()

    result = await user_service.touch(100)
    assert result.streak == 2
    assert result.max_streak == 2


async def test_touch_after_gap_resets_streak(user_service, uow, session):
    await user_service.register(100, "u", "U")
    await user_service.touch(100)  # streak=1
    # Сдвигаем last_activity на 5 дней назад (UTC — как хранит репозиторий)
    user = await uow.users.get_by_telegram_id(100)
    user.last_activity = datetime.now(UTC) - timedelta(days=5)
    await session.commit()

    result = await user_service.touch(100)
    assert result.streak == 1
    assert result.streak_broken is True
    assert result.missed_days == 5
    # max_streak сохранился
    assert result.max_streak == 1


# ═══════════════════════════════════════════════
# XP и ранги
# ═══════════════════════════════════════════════
async def test_award_xp_adds(user_service):
    await user_service.register(100, "u", "U")
    result = await user_service.award_xp(100, 50)
    assert result is not None
    assert result.total_xp == 50
    # 50 XP — всё ещё Beginner (нужно 100 для след. ранга)
    assert result.rank_changed is False


async def test_award_xp_reports_old_rank(user_service):
    await user_service.register(100, "u", "U")
    result = await user_service.award_xp(100, 500)
    assert result is not None
    assert result.old_rank == "Beginner"
    assert result.new_rank == get_rank_by_xp(500)


async def test_award_xp_promotes_rank(user_service):
    await user_service.register(100, "u", "U")
    # Начисляем столько, чтобы перескочить ранг
    result = await user_service.award_xp(100, 500)
    assert result is not None
    assert result.total_xp == 500
    # get_rank_by_xp(500) должен отличаться от Beginner
    expected_rank = get_rank_by_xp(500)
    assert result.new_rank == expected_rank
    assert result.rank_changed is True
    # Проверяем что в БД тоже сохранён
    user = await user_service.get_user(100)
    assert user.rank == expected_rank


async def test_award_xp_unknown_user_returns_none(user_service):
    # Пользователя нет — add_xp ничего не сделает, get_by_telegram_id вернёт None
    result = await user_service.award_xp(999, 50)
    assert result is None


# ═══════════════════════════════════════════════
# Статистика
# ═══════════════════════════════════════════════
async def test_add_stats(user_service, uow):
    await user_service.register(100, "u", "U")
    await user_service.add_stats(100, correct=7, total=10)
    user = await uow.users.get_by_telegram_id(100)
    assert user.total_correct == 7
    assert user.total_questions == 10


# ═══════════════════════════════════════════════
# Достижения
# ═══════════════════════════════════════════════
async def test_unlock_achievement_once(user_service):
    await user_service.register(100, "u", "U")
    first = await user_service.unlock_achievement(100, "first_lesson")
    second = await user_service.unlock_achievement(100, "first_lesson")
    assert first is True
    assert second is False  # повторно не выдаётся


async def test_check_achievements_streak_7(user_service, uow, session):
    await user_service.register(100, "u", "U")
    # Симулируем стрик 7
    user = await uow.users.get_by_telegram_id(100)
    user.streak = 7
    user.max_streak = 7
    await session.commit()

    new_achievements = await user_service.check_achievements(100)
    types = [a["type"] for a in new_achievements]
    assert "streak_7" in types


# ═══════════════════════════════════════════════
# Профиль
# ═══════════════════════════════════════════════
async def test_get_profile_returns_all_fields(user_service):
    await user_service.register(100, "u", "U")
    profile = await user_service.get_profile(100)
    assert profile is not None
    assert profile["user"].user_id == 100
    assert "lessons_completed" in profile
    assert "vocab_count" in profile
    assert "duels_won" in profile
    assert "achievements" in profile
    assert profile["accuracy"] == 0.0