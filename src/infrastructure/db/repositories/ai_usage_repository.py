from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from src.infrastructure.db.models.ai_usage_orm import AIUsageORM


class AIUsageRepository:
    """Persisted per-user daily AI usage counters."""

    @staticmethod
    def _today_bounds() -> tuple[datetime, datetime]:
        now = datetime.now(timezone.utc)
        start = datetime(now.year, now.month, now.day, tzinfo=timezone.utc)
        return start, start + timedelta(days=1)

    async def get_today(self, user_id: int) -> AIUsageORM | None:
        start, end = self._today_bounds()
        result = await self._session.execute(
            select(AIUsageORM)
            .where(
                AIUsageORM.user_id == user_id,
                AIUsageORM.day >= start,
                AIUsageORM.day < end,
            )
            .order_by(AIUsageORM.day.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    def __init__(self, session) -> None:
        self._session = session

    async def increment(
        self,
        user_id: int,
        input_tokens: int = 0,
        output_tokens: int = 0,
    ) -> AIUsageORM:
        row = await self.get_today(user_id)
        if row is None:
            row = AIUsageORM(
                user_id=user_id,
                day=datetime.now(timezone.utc),
                requests=0,
                input_tokens=0,
                output_tokens=0,
            )
            self._session.add(row)
        row.requests += 1
        row.input_tokens += int(input_tokens or 0)
        row.output_tokens += int(output_tokens or 0)
        await self._session.flush()
        return row
