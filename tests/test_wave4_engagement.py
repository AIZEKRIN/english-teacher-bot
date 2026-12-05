"""Тесты Волны 4: триал, квесты, план дня, реактивация."""
from datetime import UTC, datetime, timedelta

import pytest

from src.application.services.engagement_service import EngagementService, TRIAL_DAYS

pytestmark = pytest.mark.asyncio


async def test_trial_granted_to_new_user(uow, user_service):
    await user_service.register(100, "u", "U")
    svc = EngagementService(uow)
    assert await svc.grant_trial_if_new(100) is True
    user = await user_service.get_user(100)
    assert user.is_premium is True
    # Повторно не выдаётся.
    assert await svc.grant_trial_if_new(100) is False


async def test_trial_not_for_experienced(uow, user_service):
    await user_service.register(100, "u", "U")
    await user_service.award_xp(100, 50)
    svc = EngagementService(uow)
    assert await svc.grant_trial_if_new(100) is False


async def test_daily_quests_created_once(uow, user_service):
    await user_service.register(100, "u", "U")
    svc = EngagementService(uow)
    q1 = await svc.ensure_daily_quests(100)
    q2 = await svc.ensure_daily_quests(100)
    assert len(q1) == 3
    assert {q.id for q in q1} == {q.id for q in q2}


async def test_quest_progress_and_reward(uow, user_service):
    await user_service.register(100, "u", "U")
    svc = EngagementService(uow)
    # vocab target=5
    for _ in range(4):
        assert await svc.record_quest_progress(100, "vocab") == []
    finished = await svc.record_quest_progress(100, "vocab")
    assert len(finished) == 1 and finished[0]["reward_xp"] == 15
    user = await user_service.get_user(100)
    assert user.xp >= 15
    # Повторный прогресс после завершения — без награды.
    assert await svc.record_quest_progress(100, "vocab") == []


async def test_daily_plan_structure(uow, user_service):
    await user_service.register(100, "u", "U")
    plan = await EngagementService(uow).daily_plan(100)
    assert "due_words" in plan and "quests" in plan
    assert len(plan["quests"]) == 3


async def test_inactive_users_selection(uow, user_service):
    await user_service.register(100, "old", "Old")
    await user_service.register(200, "fresh", "Fresh")
    user = await uow.users.get_by_telegram_id(100)
    user.last_activity = (datetime.now(UTC) - timedelta(days=5)).replace(tzinfo=None)
    async with uow:
        pass
    inactive = await EngagementService(uow).inactive_users(days=3)
    ids = {u.user_id for u in inactive}
    assert 100 in ids and 200 not in ids