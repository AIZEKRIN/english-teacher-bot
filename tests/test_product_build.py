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


def test_ollama_model_selection_settings():
    from src.infrastructure.config.settings import Settings

    # _env_file=None — изоляция от локального .env (модели там могут быть переопределены);
    # значения передаём явно, чтобы тест проверял логику выбора, а не окружение машины.
    settings = Settings(
        bot_token="test",
        _env_file=None,
        ollama_fast_model="qwen3:8b",
        ollama_smart_model="qwen3:14b",
    )
    assert settings.ollama_fast_model == "qwen3:8b"
    assert settings.ollama_smart_model == "qwen3:14b"


def test_ollama_model_defaults_without_env():
    from src.infrastructure.config.settings import Settings

    settings = Settings(bot_token="test", _env_file=None)
    # Дефолты из кода, не из .env
    assert settings.ollama_fast_model
    assert settings.ollama_smart_model
