"""DI-контейнер dishka: настройки, БД, сервисы."""

from collections.abc import AsyncIterable

from dishka import Provider, Scope, provide
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from src.application.services.adaptive_learning_service import AdaptiveLearningService
from src.application.services.admin_actions_service import AdminActionsService
from src.application.services.admin_service import AdminService
from src.application.services.ai_management_service import AIManagementService
from src.application.services.ai_service import AIService
from src.application.services.assessment_service import AssessmentService
from src.application.services.champions_league_service import ChampionsLeagueService
from src.application.services.duel_service import DuelService
from src.application.services.engagement_service import EngagementService
from src.application.services.lesson_content_service import LessonContentService
from src.application.services.lesson_service import LessonService
from src.application.services.metrics_service import MetricsService
from src.application.services.premium_service import PremiumService
from src.application.services.progress_service import ProgressService
from src.application.services.tournament_service import TournamentService
from src.application.services.user_service import UserService
from src.application.services.vocabulary_service import VocabularyService
from src.application.unit_of_work import UnitOfWork
from src.infrastructure.ai.ai_client import AIClient
from src.infrastructure.config.settings import Settings
from src.infrastructure.db.session import create_engine, create_session_factory
from src.infrastructure.voice.stt_service import (
    STTService,
    WhisperLocalEngine,
)
from src.infrastructure.voice.tts_service import (
    EdgeTTSEngine,
    Pyttsx3Engine,
    RouterAITTSEngine,
    TTSService,
)


class AppProvider(Provider):
    scope = Scope.APP

    def __init__(self, settings: Settings | None = None, engine: AsyncEngine | None = None):
        """Можно передать готовые settings/engine, чтобы всё приложение
        (main, планировщик, middleware, DI) работало на ОДНОМ engine."""
        super().__init__()
        self._settings = settings
        self._engine = engine

    # ---------- инфраструктура (APP) ----------

    @provide
    def get_settings(self) -> Settings:
        if self._settings is None:
            self._settings = Settings()
        return self._settings

    @provide
    def get_engine(self, settings: Settings) -> AsyncEngine:
        if self._engine is None:
            self._engine = create_engine(settings)
        return self._engine

    @provide
    def get_session_factory(
        self, engine: AsyncEngine
    ) -> async_sessionmaker[AsyncSession]:
        return create_session_factory(engine)

    @provide
    async def get_ai_client(self, settings: Settings) -> AsyncIterable[AIClient]:
        client = AIClient(settings)
        try:
            yield client
        finally:
            await client.close()

    # ---------- голосовые сервисы (APP) ----------

    @provide
    def get_tts_service(self, settings: Settings, ai_client: AIClient) -> TTSService:
        # Если TTS выключен через .env — пустой сервис (synthesize вернёт None)
        if not settings.tts_enabled:
            return TTSService(engines=[])

        engines = []
        # edge-tts — только если явно включён (не работает через Tor;
        # с VPS-IP Microsoft может блокировать — тогда сработает RouterAI).
        if settings.tts_edge_enabled:
            engines.append(EdgeTTSEngine())
        # pyttsx3 — локальный, работает всегда на Windows
        engines.append(Pyttsx3Engine())
        # RouterAI TTS — облачный fallback для VPS (тот же ключ, что и чат).
        engines.append(RouterAITTSEngine(ai_client, model=settings.routerai_tts_model))
        return TTSService(engines=engines)

    @provide
    def get_stt_service(self, settings: Settings) -> STTService:
        # Если STT выключен через .env — пустой сервис
        if not settings.stt_enabled:
            return STTService(engines=[])

        return STTService(engines=[
            WhisperLocalEngine(model_size=settings.whisper_model, device=settings.whisper_device, compute_type=settings.whisper_compute_type, beam_size=settings.whisper_beam_size, vad_filter=settings.whisper_vad_filter),
        ])

    # ---------- сессия и UoW (REQUEST) ----------

    @provide(scope=Scope.REQUEST)
    async def get_session(
        self, factory: async_sessionmaker[AsyncSession]
    ) -> AsyncIterable[AsyncSession]:
        async with factory() as session:
            yield session

    @provide(scope=Scope.REQUEST)
    def get_uow(self, session: AsyncSession) -> UnitOfWork:
        return UnitOfWork(session)

    # ---------- сервисы (REQUEST) ----------

    @provide(scope=Scope.REQUEST)
    def get_user_service(self, uow: UnitOfWork) -> UserService:
        return UserService(uow)

    @provide(scope=Scope.REQUEST)
    def get_lesson_service(self, uow: UnitOfWork) -> LessonService:
        return LessonService(uow)

    @provide(scope=Scope.REQUEST)
    def get_metrics_service(self, uow: UnitOfWork) -> MetricsService:
        return MetricsService(uow)

    @provide(scope=Scope.REQUEST)
    def get_lesson_content_service(self, uow: UnitOfWork, ai_client: AIClient) -> LessonContentService:
        return LessonContentService(uow, ai_client)

    @provide(scope=Scope.REQUEST)
    def get_engagement_service(self, uow: UnitOfWork) -> EngagementService:
        return EngagementService(uow)

    @provide(scope=Scope.REQUEST)
    def get_champions_league_service(self, uow: UnitOfWork) -> ChampionsLeagueService:
        return ChampionsLeagueService(uow)

    @provide(scope=Scope.REQUEST)
    def get_vocabulary_service(self, uow: UnitOfWork) -> VocabularyService:
        return VocabularyService(uow)

    @provide(scope=Scope.REQUEST)
    def get_progress_service(self, uow: UnitOfWork) -> ProgressService:
        return ProgressService(uow)

    @provide(scope=Scope.REQUEST)
    def get_admin_service(self, uow: UnitOfWork, ai_client: AIClient, settings: Settings) -> AdminService:
        return AdminService(uow, ai_client, settings)

    @provide(scope=Scope.REQUEST)
    def get_admin_actions_service(
        self,
        uow: UnitOfWork,
        settings: Settings,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> AdminActionsService:
        return AdminActionsService(uow, settings, session_factory)

    @provide(scope=Scope.REQUEST)
    def get_premium_service(self, uow: UnitOfWork, settings: Settings) -> PremiumService:
        return PremiumService(uow, settings)

    @provide(scope=Scope.REQUEST)
    def get_ai_management_service(
        self, uow: UnitOfWork, settings: Settings, ai_client: AIClient
    ) -> AIManagementService:
        return AIManagementService(uow, settings, ai_client)

    @provide(scope=Scope.REQUEST)
    def get_duel_service(self, uow: UnitOfWork) -> DuelService:
        return DuelService(uow)

    @provide(scope=Scope.REQUEST)
    def get_tournament_service(self, uow: UnitOfWork) -> TournamentService:
        return TournamentService(uow)

    @provide(scope=Scope.REQUEST)
    def get_assessment_service(self, uow: UnitOfWork) -> AssessmentService:
        return AssessmentService(uow)

    @provide(scope=Scope.REQUEST)
    def get_adaptive_learning_service(self, uow: UnitOfWork) -> AdaptiveLearningService:
        return AdaptiveLearningService(uow)

    @provide(scope=Scope.REQUEST)
    def get_ai_service(self, ai_client: AIClient, uow: UnitOfWork, settings: Settings) -> AIService:
        return AIService(ai_client, uow, settings)


def build_container(settings: Settings | None = None, engine: AsyncEngine | None = None):
    """Собирает DI-контейнер. Переданные settings/engine переиспользуются,
    чтобы не плодить второй пул соединений к той же базе (важно для SQLite)."""
    from dishka import make_async_container

    return make_async_container(AppProvider(settings=settings, engine=engine))
