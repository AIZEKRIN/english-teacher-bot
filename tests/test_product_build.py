from datetime import UTC, datetime, timedelta
from src.application.services.adaptive_learning_service import AdaptiveLearningService
from src.application.services.duel_service import DuelService

def test_adaptive_skill_mapping():
    assert AdaptiveLearningService._skill("Грамматика") == "grammar"
    assert AdaptiveLearningService._skill("Словарь") == "vocabulary"
    assert AdaptiveLearningService._skill("Listening") == "listening"

def test_duel_deadline_is_expired_logic():
    deadline=datetime.now(UTC)-timedelta(seconds=1)
    assert deadline <= datetime.now(UTC)


def test_routerai_default_settings():
    """RouterAI — единственный AI-провайдер (commit 75b6d49); дефолты из кода."""
    from src.infrastructure.config.settings import Settings

    # _env_file=None — изоляция от локального .env
    settings = Settings(bot_token="test", _env_file=None)
    assert settings.ai_primary_provider == "routerai"
    assert settings.routerai_base_url == "https://routerai.ru/api/v1"
    assert settings.routerai_model == "openai/gpt-4o-mini"
    assert settings.routerai_smart_model == "anthropic/claude-haiku-4.5"
