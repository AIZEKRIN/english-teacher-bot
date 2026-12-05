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
        model: str | None = None,
        cost_rub: float = 0.0,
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
        if model:
            row.model = model
        row.cost_rub = (row.cost_rub or 0.0) + float(cost_rub or 0.0)
        await self._session.flush()
        return row

    async def add_tts_usage(self, user_id: int, chars: int, cost_rub: float = 0.0) -> None:
        """Учёт озвучки: символы + стоимость, БЕЗ списания квоты запросов."""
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
        row.tts_chars = (row.tts_chars or 0) + int(chars or 0)
        row.cost_rub = (row.cost_rub or 0.0) + float(cost_rub or 0.0)
        await self._session.flush()

    async def totals_since(self, since: datetime) -> dict:
        """Агрегаты расходов с момента since: totals + разбивка по моделям."""
        from sqlalchemy import func

        result = await self._session.execute(
            select(
                func.coalesce(func.sum(AIUsageORM.requests), 0),
                func.coalesce(func.sum(AIUsageORM.input_tokens), 0),
                func.coalesce(func.sum(AIUsageORM.output_tokens), 0),
                func.coalesce(func.sum(AIUsageORM.tts_chars), 0),
                func.coalesce(func.sum(AIUsageORM.cost_rub), 0.0),
            ).where(AIUsageORM.day >= since)
        )
        requests, inp, out, tts_chars, cost = result.one()
        by_model = await self._session.execute(
            select(
                AIUsageORM.model,
                func.coalesce(func.sum(AIUsageORM.requests), 0),
                func.coalesce(func.sum(AIUsageORM.cost_rub), 0.0),
            )
            .where(AIUsageORM.day >= since)
            .group_by(AIUsageORM.model)
        )
        return {
            "requests": int(requests),
            "input_tokens": int(inp),
            "output_tokens": int(out),
            "tts_chars": int(tts_chars),
            "cost_rub": float(cost),
            "by_model": [
                {"model": m or "legacy/до учёта", "requests": int(r), "cost_rub": float(c)}
                for m, r, c in by_model.all()
            ],
        }
