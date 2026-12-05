from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class AIResult:
    text: str
    provider: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    model: str = ""


class AIProviderError(RuntimeError):
    def __init__(self, provider: str, message: str, *, status_code: int | None = None, retryable: bool = True):
        super().__init__(message)
        self.provider = provider
        self.status_code = status_code
        self.retryable = retryable


@dataclass(slots=True)
class ProviderState:
    enabled: bool
    configured: bool
    online: bool | None = None
    cooldown_until: float = 0.0
    last_error: str | None = None
    requests: int = 0
    failures: int = 0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_latency_ms: int = 0
    fallbacks_from: int = 0
    blocked_reason: str | None = None

    def snapshot(self, now: float) -> dict[str, Any]:
        cooldown = max(0, int(self.cooldown_until - now))
        return {
            "enabled": self.enabled,
            "configured": self.configured,
            "online": self.online,
            "cooldown_seconds": cooldown,
            "last_error": self.last_error,
            "requests": self.requests,
            "failures": self.failures,
            "input_tokens": self.total_input_tokens,
            "output_tokens": self.total_output_tokens,
            "avg_latency_ms": round(self.total_latency_ms / self.requests) if self.requests else 0,
            "fallbacks_from": self.fallbacks_from,
            "blocked_reason": self.blocked_reason,
        }
