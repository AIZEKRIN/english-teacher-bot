from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from src.infrastructure.ai.ai_types import AIProviderError, AIResult, ProviderState

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class ProviderAdapter:
    name: str
    state: ProviderState
    chat_fn: Callable[..., Awaitable[AIResult]]
    health_fn: Callable[[], Awaitable[bool]]


class AIRouter:
    """Health-aware provider router. Primary is tried first, then healthy fallbacks."""

    def __init__(self, *, primary: str, fallback_enabled: bool, cooldown_seconds: int, adapters: list[ProviderAdapter]):
        self.primary = primary
        self.fallback_enabled = fallback_enabled
        self.cooldown_seconds = cooldown_seconds
        self.adapters = {item.name: item for item in adapters}
        self._lock = asyncio.Lock()
        self._last_fallbacks: list[dict[str, str]] = []

    def _ordered(self) -> list[ProviderAdapter]:
        items = list(self.adapters.values())
        primary = self.adapters.get(self.primary)
        if primary:
            items.remove(primary)
            items.insert(0, primary)
        return items

    def _usable(self, item: ProviderAdapter) -> bool:
        state = item.state
        if not state.enabled or not state.configured:
            return False
        if state.cooldown_until > time.monotonic():
            return False
        return True

    async def chat(self, messages: list[dict[str, Any]], *, temperature: float, max_tokens: int) -> AIResult:
        errors: list[str] = []
        candidates = self._ordered() if self.fallback_enabled else self._ordered()[:1]
        attempted = 0
        for item in candidates:
            if not self._usable(item):
                continue
            attempted += 1
            started = time.monotonic()
            try:
                result = await item.chat_fn(messages, temperature=temperature, max_tokens=max_tokens)
                state = item.state
                state.online = True
                state.requests += 1
                if attempted > 1:
                    state.fallbacks_from += 1
                state.total_input_tokens += result.input_tokens
                state.total_output_tokens += result.output_tokens
                state.total_latency_ms += result.latency_ms or int((time.monotonic() - started) * 1000)
                state.last_error = None
                state.blocked_reason = None
                logger.info("[AI_ROUTER] provider=%s success latency_ms=%s", item.name, result.latency_ms)
                return result
            except AIProviderError as exc:
                item.state.online = False
                item.state.failures += 1
                item.state.last_error = str(exc)
                if exc.retryable:
                    cooldown = self.cooldown_seconds
                    if exc.status_code is None and "timeout" in str(exc).lower():
                        cooldown = min(cooldown, 30)
                    item.state.cooldown_until = time.monotonic() + cooldown
                else:
                    # Permanent provider errors (for example OpenAI exhausted credits)
                    # must not slow every Telegram request. Keep provider visible in
                    # admin health but disable repeated calls until the next restart
                    # or explicit recovery.
                    if exc.status_code == 429 and (
                        "credit_balance_exhausted" in str(exc).lower()
                        or "insufficient_quota" in str(exc).lower()
                        or "no credits" in str(exc).lower()
                    ):
                        item.state.cooldown_until = time.monotonic() + 86400
                        item.state.blocked_reason = "billing/quota"
                errors.append(f"{item.name}: {exc}")
                logger.warning("[AI_ROUTER] provider=%s failed status=%s retryable=%s error=%s", item.name, exc.status_code, exc.retryable, exc)
                continue
            except Exception as exc:
                item.state.online = False
                item.state.failures += 1
                item.state.last_error = str(exc)
                item.state.cooldown_until = time.monotonic() + self.cooldown_seconds
                errors.append(f"{item.name}: {exc}")
                logger.exception("[AI_ROUTER] provider=%s unexpected failure", item.name)

        if attempted == 0:
            raise RuntimeError("AI недоступен: нет настроенного и доступного провайдера")
        raise RuntimeError("AI недоступен: " + " | ".join(errors))

    async def health(self, *, force: bool = False) -> dict[str, dict[str, Any]]:
        result: dict[str, dict[str, Any]] = {}
        for item in self.adapters.values():
            state = item.state
            if not state.enabled or not state.configured:
                state.online = False
                result[item.name] = state.snapshot(time.monotonic())
                continue
            if state.cooldown_until > time.monotonic():
                result[item.name] = state.snapshot(time.monotonic())
                continue
            try:
                state.online = await item.health_fn()
                if state.online:
                    state.last_error = None
                    state.cooldown_until = 0.0
                    state.blocked_reason = None
                result[item.name] = state.snapshot(time.monotonic())
            except Exception as exc:
                state.online = False
                state.last_error = str(exc)
                state.cooldown_until = time.monotonic() + self.cooldown_seconds
                result[item.name] = state.snapshot(time.monotonic())
        return result

    def snapshot(self) -> dict[str, Any]:
        now = time.monotonic()
        return {
            "primary": self.primary,
            "fallback_enabled": self.fallback_enabled,
            "providers": {name: adapter.state.snapshot(now) for name, adapter in self.adapters.items()},
        }
