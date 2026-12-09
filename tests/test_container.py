"""Тесты DI-контейнера: все провайдеры собираются на in-memory БД."""
import pytest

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
from src.application.services.premium_service import PremiumService
from src.application.services.progress_service import ProgressService
from src.application.services.tournament_service import TournamentService
from src.application.services.user_service import UserService
from src.application.services.vocabulary_service import VocabularyService
from src.infrastructure.ai.ai_client import AIClient
from src.infrastructure.config.settings import Settings
from src.infrastructure.di.container import build_container
from src.infrastructure.voice.stt_service import STTService
from src.infrastructure.voice.tts_service import TTSService

pytestmark = pytest.mark.asyncio

REQUEST_SERVICES = (
    UserService, LessonService, LessonContentService, EngagementService,
    ChampionsLeagueService, VocabularyService, ProgressService, AdminService,
    AdminActionsService, PremiumService, AIManagementService, DuelService,
    TournamentService, AssessmentService, AdaptiveLearningService, AIService,
)


def _settings() -> Settings:
    return Settings(bot_token="t", _env_file=None, TTS_ENABLED=True, STT_ENABLED=True)


async def test_container_resolves_app_scope(engine):
    container = build_container(_settings(), engine)
    try:
        assert (await container.get(Settings)).bot_token == "t"
        assert await container.get(AIClient) is not None
        assert await container.get(TTSService) is not None
        assert await container.get(STTService) is not None
    finally:
        await container.close()


async def test_container_resolves_request_services(engine):
    container = build_container(_settings(), engine)
    try:
        async with container() as request:
            for service_type in REQUEST_SERVICES:
                assert await request.get(service_type) is not None
    finally:
        await container.close()
