"""Тесты AIRouter (дополнение): cooldown-скип, timeout-правило, generic-ошибка,
health-пробы, snapshot и подсчёт fallback'ов.

Дополняет test_ai_router.py — покрывает ветки доступности провайдеров и health().
"""
import time

import pytest

from src.infrastructure.ai.ai_router import AIRouter, ProviderAdapter
from src.infrastructure.ai.ai_types import AIProviderError, AIResult, ProviderState

pytestmark = pytest.mark.asyncio


async def _health_ok() -> bool:
    return True


def _adapter(name, enabled=True, configured=True, chat=None, health=_health_ok, state=None):
    return ProviderAdapter(name, state or ProviderState(enabled, configured), chat, health)


async def test_no_usable_provider_raises():
    async def should_not(*a, **k):  # pragma: no cover - не должен вызваться
        raise AssertionError("called")

    router = AIRouter(
        primary="x", fallback_enabled=True, cooldown_seconds=5,
        adapters=[_adapter("x", enabled=False, chat=should_not)],
    )
    with pytest.raises(RuntimeError, match="нет настроенного"):
        await router.chat([], temperature=0.7, max_tokens=10)


async def test_skips_provider_in_cooldown():
    calls = []

    async def primary_chat(*a, **k):  # pragma: no cover - должен быть пропущен
        calls.append("primary")
        raise AssertionError("primary в cooldown, не должен вызываться")

    async def fallback_chat(*a, **k):
        calls.append("fallback")
        return AIResult("ok", "fb")

    primary_state = ProviderState(True, True)
    primary_state.cooldown_until = time.monotonic() + 100  # ещё «остывает»
    router = AIRouter(
        primary="p", fallback_enabled=True, cooldown_seconds=5,
        adapters=[_adapter("p", chat=primary_chat, state=primary_state),
                  _adapter("fb", chat=fallback_chat)],
    )
    result = await router.chat([], temperature=0.7, max_tokens=10)
    assert result.provider == "fb" and calls == ["fallback"]


async def test_timeout_uses_short_cooldown():
    async def chat(*a, **k):
        raise AIProviderError("p", "read timeout", status_code=None, retryable=True)

    state = ProviderState(True, True)
    router = AIRouter(primary="p", fallback_enabled=False, cooldown_seconds=600,
                      adapters=[_adapter("p", chat=chat, state=state)])
    with pytest.raises(RuntimeError):
        await router.chat([], temperature=0.7, max_tokens=10)
    assert state.cooldown_until <= time.monotonic() + 31  # min(600, 30)


async def test_generic_error_sets_cooldown():
    async def chat(*a, **k):
        raise ValueError("boom")

    state = ProviderState(True, True)
    router = AIRouter(primary="p", fallback_enabled=False, cooldown_seconds=42,
                      adapters=[_adapter("p", chat=chat, state=state)])
    with pytest.raises(RuntimeError):
        await router.chat([], temperature=0.7, max_tokens=10)
    assert state.failures == 1 and state.cooldown_until > time.monotonic()


async def test_fallback_disabled_does_not_try_fallback():
    calls = []

    async def primary(*a, **k):
        raise AIProviderError("p", "err", status_code=500, retryable=True)

    async def fallback(*a, **k):  # pragma: no cover
        calls.append("fb")
        return AIResult("ok", "fb")

    router = AIRouter(
        primary="p", fallback_enabled=False, cooldown_seconds=5,
        adapters=[_adapter("p", chat=primary), _adapter("fb", chat=fallback)],
    )
    with pytest.raises(RuntimeError):
        await router.chat([], temperature=0.7, max_tokens=10)
    assert calls == []  # fallback выключен


async def test_fallback_counts_increment():
    async def primary(*a, **k):
        raise AIProviderError("p", "err", status_code=503, retryable=True)

    async def fallback(*a, **k):
        return AIResult("ok", "fb")

    fb_state = ProviderState(True, True)
    router = AIRouter(
        primary="p", fallback_enabled=True, cooldown_seconds=5,
        adapters=[_adapter("p", chat=primary), _adapter("fb", chat=fallback, state=fb_state)],
    )
    await router.chat([], temperature=0.7, max_tokens=10)
    assert fb_state.fallbacks_from == 1


async def test_health_reports_states():
    router = AIRouter(
        primary="a", fallback_enabled=True, cooldown_seconds=5,
        adapters=[_adapter("a"), _adapter("off", enabled=False, chat=None)],
    )
    health = await router.health()
    assert health["a"]["online"] is True
    assert health["off"]["online"] is False


async def test_health_probe_exception_marks_offline():
    async def bad_health():
        raise RuntimeError("down")

    state = ProviderState(True, True)
    router = AIRouter(primary="a", fallback_enabled=True, cooldown_seconds=7,
                      adapters=[_adapter("a", health=bad_health, state=state)])
    health = await router.health()
    assert health["a"]["online"] is False
    assert state.cooldown_until > time.monotonic()


async def test_snapshot_shape():
    router = AIRouter(primary="a", fallback_enabled=True, cooldown_seconds=5,
                      adapters=[_adapter("a")])
    snap = router.snapshot()
    assert snap["primary"] == "a" and snap["fallback_enabled"] is True
    assert "a" in snap["providers"]
