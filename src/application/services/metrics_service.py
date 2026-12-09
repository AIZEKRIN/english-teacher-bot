"""Продуктовые метрики (read-only): DAU/WAU/MAU, регистрации, воронка онбординга, retention.

Строится на существующих таблицах (без изменений схемы). Retention — по
`created_at` (когорта) и `last_activity` (прокси возврата): история активности
не хранится, поэтому это оценка, а не точная событийная воронка.

Примечание: сравнение дат рассчитано на SQLite (naive timestamps) — дефолтный
бэкенд проекта.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from src.application.unit_of_work import UnitOfWork
from src.infrastructure.db.models.app_setting_orm import AppSettingORM
from src.infrastructure.db.models.placement_profile_orm import PlacementProfileORM
from src.infrastructure.db.models.user_orm import UserORM


def _naive(dt: datetime) -> datetime:
    return dt.replace(tzinfo=None)


class MetricsService:
    """Read-only product analytics for the admin panel."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    async def product_snapshot(self, now: datetime | None = None) -> dict:
        session = self._uow._session
        now = now or datetime.now(UTC)
        d1 = _naive(now - timedelta(days=1))
        d7 = _naive(now - timedelta(days=7))
        d30 = _naive(now - timedelta(days=30))

        async def count(*where) -> int:
            result = await session.execute(
                select(func.count()).select_from(UserORM).where(*where)
            )
            return int(result.scalar_one())

        users_total = await count()
        new_1d = await count(UserORM.created_at >= d1)
        new_7d = await count(UserORM.created_at >= d7)
        dau = await count(UserORM.last_activity >= d1)
        wau = await count(UserORM.last_activity >= d7)
        mau = await count(UserORM.last_activity >= d30)
        premium_active = await count(UserORM.is_premium.is_(True))

        placement = await session.execute(
            select(func.count()).select_from(PlacementProfileORM)
        )
        placement_done = int(placement.scalar_one())

        funnel_rows = await session.execute(
            select(AppSettingORM.value, func.count())
            .where(AppSettingORM.key.like("onboarding_stage_%"))
            .group_by(AppSettingORM.value)
        )
        onboarding_funnel = {str(stage): int(total) for stage, total in funnel_rows.all()}

        retention = await self._retention(session, now, d1, d7, d30)

        return {
            "users_total": users_total,
            "new_1d": new_1d,
            "new_7d": new_7d,
            "dau": dau,
            "wau": wau,
            "mau": mau,
            "premium_active": premium_active,
            "placement_done": placement_done,
            "onboarding_funnel": onboarding_funnel,
            "retention": retention,
        }

    @staticmethod
    async def _retention(session, now: datetime, d1, d7, d30) -> dict:
        """Оценка retention D1/D7 по недавним когортам (registered within 30 дней)."""
        rows = (
            await session.execute(
                select(UserORM.created_at, UserORM.last_activity).where(UserORM.created_at >= d30)
            )
        ).all()

        def _aware(dt: datetime) -> datetime:
            return dt if dt.tzinfo else dt.replace(tzinfo=UTC)

        d1a, d7a = _aware(now - timedelta(days=1)), _aware(now - timedelta(days=7))
        d1_eligible = d1_returned = d7_eligible = d7_returned = 0
        for created, last in rows:
            if created is None or last is None:
                continue
            created, last = _aware(created), _aware(last)
            if created <= d1a:
                d1_eligible += 1
                if last >= created + timedelta(days=1):
                    d1_returned += 1
            if created <= d7a:
                d7_eligible += 1
                if last >= created + timedelta(days=7):
                    d7_returned += 1

        def pct(part: int, whole: int) -> int:
            return round(part / whole * 100) if whole else 0

        return {
            "d1": pct(d1_returned, d1_eligible),
            "d7": pct(d7_returned, d7_eligible),
            "d1_cohort": d1_eligible,
            "d7_cohort": d7_eligible,
        }
