from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.db.repositories import (
    AchievementRepository,
    AdminAuditRepository,
    AIUsageRepository,
    AppSettingsRepository,
    DuelRepository,
    KnowledgeRepository,
    LessonRepository,
    MemoryRepository,
    MistakeRepository,
    PaymentRepository,
    PlacementRepository,
    TournamentRepository,
    UserRepository,
    VocabularyRepository,
)


class UnitOfWork:
    """Транзакционная граница. Все репозитории — в одной сессии."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self.users = UserRepository(session)
        self.lessons = LessonRepository(session)
        self.vocabulary = VocabularyRepository(session)
        self.duels = DuelRepository(session)
        self.achievements = AchievementRepository(session)
        self.tournaments = TournamentRepository(session)
        self.placement = PlacementRepository(session)
        self.mistakes = MistakeRepository(session)
        self.knowledge = KnowledgeRepository(session)
        self.ai_usage = AIUsageRepository(session)
        self.memory = MemoryRepository(session)
        self.admin_audit = AdminAuditRepository(session)
        self.payments = PaymentRepository(session)
        self.app_settings = AppSettingsRepository(session)

    async def commit(self) -> None:
        await self._session.commit()

    async def rollback(self) -> None:
        await self._session.rollback()

    async def __aenter__(self) -> UnitOfWork:
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        if exc_type is not None:
            await self.rollback()
        else:
            await self.commit()
