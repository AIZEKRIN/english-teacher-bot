"""Тесты Этапа 1: приоритет RouterAI, резервный провайдер, выбор fast/smart модели."""
from types import SimpleNamespace

import pytest

from src.infrastructure.ai.ai_router import AIRouter, ProviderAdapter
from src.infrastructure.ai.ai_types import AIProviderError, AIResult, ProviderState
from src.infrastructure.ai.providers import OpenAICompatibleProvider
from src.infrastructure.config.settings import Settings


def _settings(**overrides) -> Settings:
    # _env_file=None: тест проверяет дефолты кода, а не локальный .env
    return Settings(bot_token="test", _env_file=None, **overrides)


def test_default_primary_is_routerai():
    settings = _settings()
    assert settings.ai_primary_provider == "routerai"
    assert settings.routerai_base_url == "https://routerai.ru/api/v1"
    assert settings.routerai_model == "openai/gpt-4o-mini"


def test_routerai_not_configured_without_key():
    settings = _settings()
    assert settings.is_routerai_configured is False
    settings_with_key = _settings(routerai_api_key="test-key")
    assert settings_with_key.is_routerai_configured is True


def test_smart_model_selection():
    provider = OpenAICompatibleProvider(
        "routerai", SimpleNamespace(ai_provider_timeout=30),
        api_key="k", base_url="https://routerai.ru/api/v1",
        model="openai/gpt-4o-mini", proxy=None,
        smart_model="anthropic/claude-haiku-4.5",
    )
    assert provider._select_model(500) == "openai/gpt-4o-mini"
    assert provider._select_model(699) == "openai/gpt-4o-mini"
    assert provider._select_model(700) == "anthropic/claude-haiku-4.5"
    assert provider._select_model(1500) == "anthropic/claude-haiku-4.5"


def test_smart_model_optional():
    provider = OpenAICompatibleProvider(
        "openai", SimpleNamespace(ai_provider_timeout=30),
        api_key="k", base_url=None, model="gpt-4o-mini", proxy=None,
    )
    assert provider._select_model(5000) == "gpt-4o-mini"


@pytest.mark.asyncio
async def test_routerai_primary_then_fallback_fallback():
    calls = []

    async def cloud_down(*args, **kwargs):
        calls.append("routerai")
        raise AIProviderError("routerai", "502 bad gateway", status_code=502, retryable=True)

    async def local_ok(*args, **kwargs):
        calls.append("fallback")
        return AIResult("ok", "fallback", latency_ms=5)

    async def health():
        return True

    router = AIRouter(
        primary="routerai", fallback_enabled=True, cooldown_seconds=10,
        adapters=[
            ProviderAdapter("routerai", ProviderState(True, True), cloud_down, health),
            ProviderAdapter("fallback", ProviderState(True, True), local_ok, health),
        ],
    )
    result = await router.chat([], temperature=0.7, max_tokens=100)
    assert result.provider == "fallback"
    assert calls == ["routerai", "fallback"]


@pytest.mark.asyncio
async def test_routerai_success_skips_fallback():
    async def cloud_ok(*args, **kwargs):
        return AIResult("fast cloud", "routerai", latency_ms=2)

    async def local_should_not_run(*args, **kwargs):
        raise AssertionError("fallback was called despite healthy routerai")

    async def health():
        return True

    router = AIRouter(
        primary="routerai", fallback_enabled=True, cooldown_seconds=10,
        adapters=[
            ProviderAdapter("routerai", ProviderState(True, True), cloud_ok, health),
            ProviderAdapter("fallback", ProviderState(True, True), local_should_not_run, health),
        ],
    )
    result = await router.chat([], temperature=0.7, max_tokens=100)
    assert result.text == "fast cloud"
    assert result.provider == "routerai"


@pytest.mark.asyncio
async def test_unconfigured_routerai_skipped():
    async def should_not_run(*args, **kwargs):
        raise AssertionError("unconfigured routerai was called")

    async def local_ok(*args, **kwargs):
        return AIResult("ok", "fallback")

    async def health():
        return True

    router = AIRouter(
        primary="routerai", fallback_enabled=True, cooldown_seconds=10,
        adapters=[
            ProviderAdapter("routerai", ProviderState(True, False), should_not_run, health),
            ProviderAdapter("fallback", ProviderState(True, True), local_ok, health),
        ],
    )
    result = await router.chat([], temperature=0.7, max_tokens=100)
    assert result.provider == "fallback"
