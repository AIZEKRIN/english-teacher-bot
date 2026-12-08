"""Онбординг: стадии первого знакомства + прогрессивное меню.

Стадия хранится в app_settings per-user (переживает рестарты):
  new → demo_done → tested → lesson_done → graduate (полное меню)
"""
from __future__ import annotations

from src.application.unit_of_work import UnitOfWork

STAGE_NEW = "new"
STAGE_DEMO = "demo_done"
STAGE_TESTED = "tested"
STAGE_LESSON = "lesson_done"
STAGE_GRADUATE = "graduate"

_ORDER = [STAGE_NEW, STAGE_DEMO, STAGE_TESTED, STAGE_LESSON, STAGE_GRADUATE]


def _key(user_id: int) -> str:
    return f"onboarding_stage_{user_id}"


async def get_stage(uow: UnitOfWork, user_id: int) -> str:
    stage = await uow.app_settings.get(_key(user_id))
    return stage if stage in _ORDER else STAGE_NEW


async def set_stage(uow: UnitOfWork, user_id: int, stage: str) -> None:
    if stage not in _ORDER:
        return
    current = await get_stage(uow, user_id)
    # Стадия только растёт (нельзя откатить онбординг случайным вызовом).
    if _ORDER.index(stage) <= _ORDER.index(current):
        return
    async with uow:
        await uow.app_settings.set(_key(user_id), stage)


async def is_new(uow: UnitOfWork, user_id: int) -> bool:
    return await get_stage(uow, user_id) == STAGE_NEW
