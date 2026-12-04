"""Тесты управления ИИ из админки: БД-приоритет, runtime-применение, валидация."""

import pytest

from src.application.services.ai_management_service import (
    KEY_API_KEY,
    KEY_MODEL,
    AIManagementService,
)
from src.infrastructure.ai.ai_client import AIClient
from src.infrastructure.config.settings import Settings

pytestmark = pytest.mark.asyncio


def _settings(**kwargs) -> Settings:
    return Settings(bot_token="test", _env_file=None, **kwargs)


@pytest.fixture
def ai_client():
    return AIClient(_settings(routerai_api_key="env-key-1234567890"))


async def _service(uow, ai_client, settings=None) -> AIManagementService:
    return AIManagementService(
        uow, settings or _settings(routerai_api_key="env-key-1234567890"), ai_client
    )


async def test_fallback_to_env_when_db_empty(uow, ai_client):
    svc = await _service(uow, ai_client)
    assert await svc.effective_api_key() == "env-key-1234567890"
    assert await svc.effective_model() == "openai/gpt-4o-mini"
    st = await svc.status()
    assert st["key_source"] == ".env"
    assert st["model_source"] == ".env"


async def test_db_overrides_env(uow, ai_client):
    svc = await _service(uow, ai_client)
    await svc.set_api_key("db-key-abcdefghij")
    await svc.set_model("deepseek/deepseek-chat")
    assert await svc.effective_api_key() == "db-key-abcdefghij"
    assert await svc.effective_model() == "deepseek/deepseek-chat"
    st = await svc.status()
    assert st["key_source"] == "БД (админка)"
    assert st["model_source"] == "БД (админка)"
    # Ключ маскируется, целиком не светится.
    assert "abcdefghij" not in st["key_masked"]


async def test_set_key_applies_to_live_client(uow, ai_client):
    svc = await _service(uow, ai_client)
    await svc.set_api_key("new-live-key-999")
    # Провайдер и роутер обновились без пересоздания AIClient.
    assert ai_client._routerai._api_key == "new-live-key-999"
    assert ai_client._router.adapters["routerai"].state.configured is True


async def test_set_model_applies_to_live_client(uow, ai_client):
    svc = await _service(uow, ai_client)
    await svc.set_model("anthropic/claude-haiku-4.5")
    assert ai_client._routerai.model == "anthropic/claude-haiku-4.5"


async def test_invalid_key_rejected(uow, ai_client):
    svc = await _service(uow, ai_client)
    with pytest.raises(ValueError):
        await svc.set_api_key("short")
    with pytest.raises(ValueError):
        await svc.set_api_key("key with spaces inside")
    assert await uow.app_settings.get(KEY_API_KEY) is None


async def test_invalid_model_rejected(uow, ai_client):
    svc = await _service(uow, ai_client)
    with pytest.raises(ValueError):
        await svc.set_model("gpt-4o-mini")  # без provider/
    assert await uow.app_settings.get(KEY_MODEL) is None


async def test_reset_to_env(uow, ai_client):
    settings = _settings(routerai_api_key="env-key-1234567890")
    svc = AIManagementService(uow, settings, ai_client)
    await svc.set_api_key("db-key-abcdefghij")
    await svc.set_model("deepseek/deepseek-chat")
    await svc.reset_to_env()
    assert await uow.app_settings.get(KEY_API_KEY) is None
    assert await uow.app_settings.get(KEY_MODEL) is None
    assert ai_client._routerai._api_key == "env-key-1234567890"
    assert ai_client._routerai.model == "openai/gpt-4o-mini"


async def test_apply_db_overrides_on_startup(uow):
    # Симулируем: в БД сохранены значения, бот стартует с другим .env.
    async with uow:
        await uow.app_settings.set(KEY_API_KEY, "stored-key-abcdef")
        await uow.app_settings.set(KEY_MODEL, "deepseek/deepseek-chat")
    fresh_client = AIClient(_settings(routerai_api_key="env-key-1234567890"))
    svc = AIManagementService(uow, _settings(), fresh_client)
    await svc.apply_db_overrides()
    assert fresh_client._routerai._api_key == "stored-key-abcdef"
    assert fresh_client._routerai.model == "deepseek/deepseek-chat"
    await fresh_client.close()


async def test_key_change_clears_billing_block(uow, ai_client):
    svc = await _service(uow, ai_client)
    state = ai_client._router.adapters["routerai"].state
    state.cooldown_until = 9999999999.0
    state.blocked_reason = "billing/quota"
    await svc.set_api_key("fresh-paid-key-777")
    assert state.cooldown_until == 0.0
    assert state.blocked_reason is None
