from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select

from src.application.unit_of_work import UnitOfWork
from src.infrastructure.ai.ai_client import AIClient
from src.infrastructure.config.settings import Settings
from src.infrastructure.db.models.ai_usage_orm import AIUsageORM
from src.infrastructure.db.models.duel_orm import DuelORM
from src.infrastructure.db.models.lesson_orm import LessonORM
from src.infrastructure.db.models.test_orm import TestORM
from src.infrastructure.db.models.user_orm import UserORM
from src.infrastructure.db.models.user_progress_orm import UserProgressORM
from src.infrastructure.db.models.user_mistake_orm import UserMistakeORM
from src.infrastructure.db.models.vocabulary_orm import VocabularyWordORM
from src.infrastructure.scheduler.scheduler import get_scheduler_snapshot


class AdminService:
    """Read-only administrative statistics and operational snapshots."""

    def __init__(self, uow: UnitOfWork, ai_client: AIClient, settings: Settings) -> None:
        self._uow = uow
        self._ai = ai_client
        self._settings = settings

    async def snapshot(self) -> dict:
        session = self._uow._session
        today = datetime.now(timezone.utc).date()

        async def count(model) -> int:
            result = await session.execute(select(func.count()).select_from(model))
            return int(result.scalar_one())

        ai_result = await session.execute(
            select(
                func.coalesce(func.sum(AIUsageORM.requests), 0),
                func.coalesce(func.sum(AIUsageORM.input_tokens), 0),
                func.coalesce(func.sum(AIUsageORM.output_tokens), 0),
            ).where(func.date(AIUsageORM.day) == today)
        )
        ai_requests, ai_input, ai_output = ai_result.one()

        active_duels = await session.execute(
            select(func.count()).select_from(DuelORM).where(DuelORM.status.in_(["waiting", "active"]))
        )
        lessons_by_level = await session.execute(
            select(LessonORM.level, func.count()).group_by(LessonORM.level).order_by(LessonORM.level)
        )
        recent_result = await session.execute(select(UserORM).order_by(UserORM.created_at.desc()).limit(10))

        return {
            "users": await count(UserORM),
            "lessons": await count(LessonORM),
            "tests": await count(TestORM),
            "vocabulary": await count(VocabularyWordORM),
            "mistakes": await count(UserMistakeORM),
            "progress_rows": await count(UserProgressORM),
            "active_duels": int(active_duels.scalar_one()),
            "ai_requests_today": int(ai_requests or 0),
            "ai_input_tokens_today": int(ai_input or 0),
            "ai_output_tokens_today": int(ai_output or 0),
            "lessons_by_level": [(str(level), int(total)) for level, total in lessons_by_level.all()],
            "recent_users": list(recent_result.scalars().all()),
            "scheduler": get_scheduler_snapshot(),
            "ai_router": self._ai.router_snapshot(),
        }

    async def ai_status(self, *, force: bool = False) -> dict:
        return await self._ai.health_snapshot(force=force)

    async def cost_report(self) -> dict:
        """Расходы на ИИ: сегодня / 7 дней / 30 дней / всё время."""
        from datetime import timedelta

        now = datetime.now(timezone.utc)
        today_start = datetime(now.year, now.month, now.day, tzinfo=timezone.utc)
        repo = self._uow.ai_usage
        return {
            "today": await repo.totals_since(today_start),
            "week": await repo.totals_since(now - timedelta(days=7)),
            "month": await repo.totals_since(now - timedelta(days=30)),
            "all": await repo.totals_since(datetime(2000, 1, 1, tzinfo=timezone.utc)),
        }

    async def recent_audit(self, limit: int = 15) -> list:
        """Последние записи журнала действий админов."""
        return await self._uow.admin_audit.recent(limit)

    async def user_card(self, user_id: int):
        """Карточка пользователя для управления (ORM или None)."""
        return await self._uow.users.get_by_telegram_id(user_id)

    def system_snapshot(self) -> dict:
        return {
            "database": self._settings.database_url,
            "ai_enabled": self._settings.ai_enabled,
            "ollama_enabled": self._settings.ollama_enabled,
            "routerai_configured": self._settings.is_routerai_configured,
            "gemini_configured": self._settings.is_gemini_configured,
            "openai_configured": self._settings.is_openai_configured,
            "health": f"{self._settings.health_host}:{self._settings.health_port}",
            "admins": len(self._settings.admin_ids),
            "primary": self._settings.ai_primary_provider,
            "fallback": self._settings.ai_fallback_enabled,
        }
