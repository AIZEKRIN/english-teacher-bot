"""Антифарм XP: кулдаун наград в повторяемых мини-играх.

Играть можно сколько угодно, но XP за квиз/песни/escape начисляется
не чаще раза в COOLDOWN_HOURS. Хранится в app_settings (переживает рестарты).
"""
from __future__ import annotations

from datetime import UTC, datetime

from src.application.unit_of_work import UnitOfWork

COOLDOWN_HOURS = 6


async def can_award(uow: UnitOfWork, user_id: int, game: str) -> bool:
    key = f"xp_cooldown_{game}_{user_id}"
    last = await uow.app_settings.get(key)
    if not last:
        return True
    try:
        elapsed = datetime.now(UTC) - datetime.fromisoformat(last)
        return elapsed.total_seconds() >= COOLDOWN_HOURS * 3600
    except ValueError:
        return True


async def mark_awarded(uow: UnitOfWork, user_id: int, game: str) -> None:
    async with uow:
        await uow.app_settings.set(f"xp_cooldown_{game}_{user_id}", datetime.now(UTC).isoformat())
