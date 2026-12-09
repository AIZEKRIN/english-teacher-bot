"""Тесты UserService (дополнение): редко-задействованные ветки.

Покрывает: первый touch (нет last_activity), XP=0 / отрицательный XP незнакомцу,
простой add_xp, learning insights/context, безопасные обёртки _safe_check/_safe_count.
"""
import pytest

from src.application.services.user_service import UserService

pytestmark = pytest.mark.asyncio


async def test_touch_first_time_sets_streak(uow, user_service):
    await user_service.register(100, "u", "U")
    async with uow:
        user = await uow.users.get_by_telegram_id(100)
        user.last_activity = None  # эмуляция «первой» активности

    result = await user_service.touch(100)
    assert result is not None and result.streak == 1


async def test_award_xp_zero_returns_current_rank(user_service):
    await user_service.register(100, "u", "U")
    result = await user_service.award_xp(100, 0)
    assert result is not None and result.new_rank is None


async def test_award_xp_negative_unknown_user_is_none(user_service):
    assert await user_service.award_xp(999, -5) is None


async def test_add_xp_plain(user_service):
    await user_service.register(100, "u", "U")
    await user_service.add_xp(100, 7)
    assert (await user_service.get_user(100)).xp == 7


async def test_learning_insights_none_for_unknown(user_service):
    assert await user_service.get_learning_insights(999) is None


async def test_learning_insights_counts_mistakes(user_service):
    await user_service.register(100, "u", "U")
    await user_service.record_mistake(user_id=100, question="q", user_answer="a", correct_answer="b")
    insights = await user_service.get_learning_insights(100)
    assert insights is not None and insights["mistake_count"] == 1


async def test_learning_context_known_user(user_service):
    await user_service.register(100, "u", "U")
    assert (await user_service.get_learning_context(100)).startswith("Контекст ученика")


async def test_learning_context_unknown_user_fallback(user_service):
    assert "неизвестен" in await user_service.get_learning_context(999)


async def test_safe_check_and_count_swallow_attribute_error():
    async def boom():
        raise AttributeError("нет метода")

    assert await UserService._safe_check(boom) is False
    assert await UserService._safe_count(boom) == 0
