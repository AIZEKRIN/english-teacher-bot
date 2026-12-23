"""Волна 4: план дня, реактивация спящих, триал Premium, ежедневные квесты."""
from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from src.application.unit_of_work import UnitOfWork
from src.infrastructure.db.models.quest_orm import DailyQuestORM
from src.infrastructure.db.models.user_orm import UserORM

logger = logging.getLogger(__name__)

TRIAL_DAYS = 3

QUEST_DEFS = [
    ("lesson", "📚 Пройди тест урока", 1, 20),
    ("vocab", "🧠 Повтори 5 слов", 5, 15),
    ("pronunciation", "🎙 Потренируй произношение", 1, 15),
]


class EngagementService:
    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    # ─── Триал Premium ───
    async def grant_trial_if_new(self, user_id: int) -> bool:
        """3 дня Premium новичку: только если xp==0 и premium ещё не было."""
        from src.application.services.premium_service import PremiumService
        from src.infrastructure.config.settings import Settings

        user = await self._uow.users.get_by_telegram_id(user_id)
        if user is None or (user.xp or 0) > 0 or user.is_premium:
            return False
        svc = PremiumService(self._uow, Settings(bot_token="trial"))
        await svc.grant(user_id, TRIAL_DAYS)
        logger.info("ENGAGE: триал Premium %d дней выдан %d", TRIAL_DAYS, user_id)
        return True

    # ─── План дня ───
    async def daily_plan(self, user_id: int) -> dict:
        due_words = await self._uow.vocabulary.count_due_words(user_id)
        from src.application.services.adaptive_learning_service import AdaptiveLearningService

        adaptive = AdaptiveLearningService(self._uow)
        from src.application.services.assessment_service import AssessmentService
        from src.application.services.lesson_selection import pick_lessons_for_user

        _profile, _level, lessons = await pick_lessons_for_user(
            user_id, AssessmentService(self._uow), adaptive, limit=1
        )
        # урок дня уже выбран с учётом уровня (pick_lessons_for_user)
        quests = await self.ensure_daily_quests(user_id)
        return {
            "due_words": due_words,
            "lesson": lessons[0] if lessons else None,
            "quests": quests,
        }

    # ─── Квесты ───
    async def ensure_daily_quests(self, user_id: int) -> list[DailyQuestORM]:
        today = datetime.now(UTC).date()
        result = await self._uow._session.execute(
            select(DailyQuestORM).where(DailyQuestORM.user_id == user_id)
        )
        existing = [q for q in result.scalars().all() if q.date and q.date.date() == today]
        if existing:
            return existing
        created = []
        async with self._uow:
            for qtype, desc, target, reward in QUEST_DEFS:
                q = DailyQuestORM(
                    user_id=user_id, quest_type=qtype, description=desc,
                    target=target, current=0, completed=False, reward_xp=reward,
                    date=datetime.now(UTC),
                )
                self._uow._session.add(q)
                created.append(q)
            await self._uow._session.flush()
        return created

    async def record_quest_progress(self, user_id: int, quest_type: str, amount: int = 1) -> list[dict]:
        """Прогресс квеста; при завершении начисляет XP. Возвращает завершённые."""
        from src.application.services.user_service import UserService

        quests = await self.ensure_daily_quests(user_id)
        finished = []
        async with self._uow:
            for q in quests:
                if q.quest_type != quest_type or q.completed:
                    continue
                q.current = min(q.target, (q.current or 0) + amount)
                if q.current >= q.target:
                    q.completed = True
                    finished.append({"description": q.description, "reward_xp": q.reward_xp})
            await self._uow._session.flush()
        if finished:
            users = UserService(self._uow)
            for f in finished:
                await users.award_xp(user_id, f["reward_xp"])
        return finished

    # ─── Реактивация ───
    async def inactive_users(self, days: int = 3, limit: int = 500) -> list[UserORM]:
        cutoff = datetime.now(UTC) - timedelta(days=days)
        result = await self._uow._session.execute(
            select(UserORM).where(
                UserORM.is_banned.is_(False),
                UserORM.last_activity.is_not(None),
                UserORM.last_activity < cutoff.replace(tzinfo=None),
            ).limit(limit)
        )
        return list(result.scalars().all())
