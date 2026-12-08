import pytest

from src.infrastructure.ai.ai_router import AIRouter, ProviderAdapter
from src.infrastructure.ai.ai_types import AIProviderError, AIResult, ProviderState


@pytest.mark.asyncio
async def test_router_falls_back_after_provider_error():
    calls = []

    async def bad(*args, **kwargs):
        calls.append("gemini")
        raise AIProviderError("gemini", "403 region", status_code=403, retryable=False)

    async def good(*args, **kwargs):
        calls.append("fallback")
        return AIResult("ok", "fallback", latency_ms=5)

    async def health():
        return True

    router = AIRouter(
        primary="gemini", fallback_enabled=True, cooldown_seconds=10,
        adapters=[
            ProviderAdapter("gemini", ProviderState(True, True), bad, health),
            ProviderAdapter("fallback", ProviderState(True, True), good, health),
        ],
    )
    result = await router.chat([], temperature=.7, max_tokens=10)
    assert result.text == "ok"
    assert calls == ["gemini", "fallback"]


@pytest.mark.asyncio
async def test_router_does_not_use_disabled_provider():
    async def should_not(*args, **kwargs):
        raise AssertionError("disabled provider was called")

    async def good(*args, **kwargs):
        return AIResult("ok", "fallback")

    async def health():
        return True

    router = AIRouter(
        primary="gemini", fallback_enabled=True, cooldown_seconds=10,
        adapters=[
            ProviderAdapter("gemini", ProviderState(False, True), should_not, health),
            ProviderAdapter("fallback", ProviderState(True, True), good, health),
        ],
    )
    assert (await router.chat([], temperature=.7, max_tokens=10)).provider == "fallback"


@pytest.mark.asyncio
async def test_router_billing_error_enters_long_cooldown_without_disabling_provider():
    async def bad(*args, **kwargs):
        raise AIProviderError(
            "openai", "credit_balance_exhausted", status_code=429, retryable=False
        )

    async def health():
        return True

    state = ProviderState(True, True)
    router = AIRouter(
        primary="openai",
        fallback_enabled=False,
        cooldown_seconds=10,
        adapters=[ProviderAdapter("openai", state, bad, health)],
    )
    with pytest.raises(RuntimeError):
        await router.chat([], temperature=.7, max_tokens=10)

    assert state.enabled is True
    assert state.blocked_reason == "billing/quota"
    assert state.cooldown_until > 0


@pytest.mark.asyncio
async def test_router_clears_billing_block_after_success():
    async def good(*args, **kwargs):
        return AIResult("ok", "openai", latency_ms=2)

    async def health():
        return True

    state = ProviderState(True, True, blocked_reason="billing/quota")
    router = AIRouter(
        primary="openai",
        fallback_enabled=False,
        cooldown_seconds=10,
        adapters=[ProviderAdapter("openai", state, good, health)],
    )
    result = await router.chat([], temperature=.7, max_tokens=10)
    assert result.text == "ok"
    assert state.blocked_reason is None
