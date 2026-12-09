"""Тесты MetricsService: количественные метрики, воронка онбординга и retention."""
from datetime import UTC, datetime, timedelta

import pytest

from src.application.services.metrics_service import MetricsService
from src.infrastructure.db.models.placement_profile_orm import PlacementProfileORM
from src.infrastructure.db.models.user_orm import UserORM

pytestmark = pytest.mark.asyncio

NOW = datetime.now(UTC)


def _ago(days: float) -> datetime:
    return (NOW - timedelta(days=days)).replace(tzinfo=None)


async def _add_user(uow, uid: int, *, created_days_ago: float,
                    last_active_days_ago: float | None = None, premium: bool = False) -> None:
    async with uow:
        user = UserORM(
            user_id=uid,
            created_at=_ago(created_days_ago),
            last_activity=None if last_active_days_ago is None else _ago(last_active_days_ago),
            is_premium=premium,
        )
        uow._session.add(user)
        await uow._session.flush()


async def test_snapshot_counts(uow):
    await _add_user(uow, 1, created_days_ago=10, last_active_days_ago=0, premium=True)
    await _add_user(uow, 2, created_days_ago=3, last_active_days_ago=10)
    await _add_user(uow, 3, created_days_ago=0)

    snap = await MetricsService(uow).product_snapshot(now=NOW)

    assert snap["users_total"] == 3
    assert snap["new_1d"] == 1   # только user3
    assert snap["new_7d"] == 2   # user2 + user3
    assert snap["dau"] == 1      # user1 активен сегодня
    assert snap["wau"] == 1      # user1 в пределах 7 дней
    assert snap["mau"] == 2      # user1 (0д) + user2 (10д)
    assert snap["premium_active"] == 1


async def test_retention_d1(uow):
    # Когорта (регистрация 5 дней назад): один вернулся на 2-й день, второй — нет.
    await _add_user(uow, 1, created_days_ago=5, last_active_days_ago=3)
    await _add_user(uow, 2, created_days_ago=5, last_active_days_ago=5)
    await _add_user(uow, 3, created_days_ago=5)  # никогда не был активен → не в когорте

    r = (await MetricsService(uow).product_snapshot(now=NOW))["retention"]
    assert r["d1_cohort"] == 2       # user3 без last_activity исключён
    assert r["d1"] == 50


async def test_onboarding_funnel_and_placement(uow):
    async with uow:
        await uow.app_settings.set("onboarding_stage_1", "new")
        await uow.app_settings.set("onboarding_stage_2", "graduate")
        await uow.app_settings.set("onboarding_stage_3", "graduate")
        uow._session.add(PlacementProfileORM(
            user_id=1, cefr_level="B1", score=8, total=12, confidence=70,
            skill_scores={}, completed_at=_ago(1),
        ))
        await uow._session.flush()

    snap = await MetricsService(uow).product_snapshot(now=NOW)
    assert snap["onboarding_funnel"] == {"new": 1, "graduate": 2}
    assert snap["placement_done"] == 1
