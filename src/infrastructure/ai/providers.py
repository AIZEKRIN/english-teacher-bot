from __future__ import annotations

import asyncio
import time
from typing import Any

import aiohttp

from src.infrastructure.ai.ai_types import AIProviderError, AIResult

try:
    import httpx
except ImportError:  # pragma: no cover
    httpx = None

try:
    from openai import AsyncOpenAI
except ImportError:  # pragma: no cover
    AsyncOpenAI = None


class OpenAICompatibleProvider:
    def __init__(
        self,
        name: str,
        settings,
        *,
        api_key: str | None,
        base_url: str | None,
        model: str,
        proxy: str | None,
        smart_model: str | None = None,
        smart_threshold_tokens: int = 700,
    ):
        self.name = name
        self.settings = settings
        self.model = model
        # РћРїС†РёРѕРЅР°Р»СЊРЅР°СЏ В«СѓРјРЅР°СЏВ» РјРѕРґРµР»СЊ РґР»СЏ РґР»РёРЅРЅС‹С… РѕС‚РІРµС‚РѕРІ (СЌСЃСЃРµ, СЂР°Р·Р±РѕСЂС‹):
        # РµСЃР»Рё max_tokens >= РїРѕСЂРѕРіР° вЂ” РёСЃРїРѕР»СЊР·СѓРµРј РµС‘ РІРјРµСЃС‚Рѕ Р±С‹СЃС‚СЂРѕР№.
        self.smart_model = smart_model
        self.smart_threshold_tokens = smart_threshold_tokens
        self._client = None
        self._api_key = api_key
        self._base_url = base_url
        self._proxy = proxy

    async def update_credentials(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        smart_model: str | None = None,
    ) -> None:
        """Runtime-РѕР±РЅРѕРІР»РµРЅРёРµ РєР»СЋС‡Р°/РјРѕРґРµР»Рё (РёР· Р°РґРјРёРЅРєРё) Р±РµР· РїРµСЂРµР·Р°РїСѓСЃРєР° Р±РѕС‚Р°.

        РџСЂРё СЃРјРµРЅРµ РєР»СЋС‡Р° РїРµСЂРµСЃРѕР·РґР°С‘Рј HTTP-РєР»РёРµРЅС‚; СЃРјРµРЅР° РјРѕРґРµР»Рё вЂ” РјРіРЅРѕРІРµРЅРЅР°СЏ.
        """
        changed_client = False
        if api_key is not None and api_key != self._api_key:
            self._api_key = api_key or None
            changed_client = True
        if model:
            self.model = model
        if smart_model:
            self.smart_model = smart_model
        if changed_client:
            await self.close()
            self._client = None

    def _select_model(self, max_tokens: int) -> str:
        if self.smart_model and max_tokens >= self.smart_threshold_tokens:
            return self.smart_model
        return self.model

    @property
    def configured(self) -> bool:
        return bool(self._api_key and AsyncOpenAI is not None)

    def _client_instance(self):
        if self._client is not None:
            return self._client
        if not self.configured:
            return None
        kwargs: dict[str, Any] = {
            "api_key": self._api_key,
            "max_retries": 0,
            "timeout": self.settings.ai_provider_timeout,
        }
        if self._base_url:
            kwargs["base_url"] = self._base_url
        if self._proxy:
            if httpx is None:
                raise RuntimeError("httpx is required for proxy-enabled cloud AI")
            kwargs["http_client"] = httpx.AsyncClient(proxy=self._proxy, timeout=self.settings.ai_provider_timeout)
        self._client = AsyncOpenAI(**kwargs)
        return self._client

    async def health(self) -> bool:
        client = self._client_instance()
        if client is None:
            return False
        try:
            await client.models.list()
            return True
        except Exception:
            return False

    async def chat(self, messages: list[dict[str, Any]], *, temperature: float, max_tokens: int) -> AIResult:
        client = self._client_instance()
        if client is None:
            raise AIProviderError(self.name, f"{self.name} is not configured", retryable=False)
        started = time.monotonic()
        used_model = self._select_model(max_tokens)
        try:
            response = await client.chat.completions.create(
                model=used_model,
                messages=messages,
                max_tokens=max_tokens,
                temperature=temperature,
            )
            text = response.choices[0].message.content or ""
            if not text:
                raise AIProviderError(self.name, "empty response")
            usage = getattr(response, "usage", None)
            return AIResult(
                text=text,
                provider=self.name,
                input_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
                output_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
                latency_ms=int((time.monotonic() - started) * 1000),
                model=used_model,
            )
        except AIProviderError:
            raise
        except Exception as exc:
            status = getattr(exc, "status_code", None)
            text = str(exc)
            lowered = text.lower()
            quota_error = (
                status == 429
                and (
                    "insufficient_quota" in lowered
                    or "credit_balance_exhausted" in lowered
                    or "no credits" in lowered
                    or "billing" in lowered
                )
            )
            # Exhausted credits are configuration/billing problems, not temporary outages.
            # Do not repeatedly retry this provider for every Telegram message.
            raise AIProviderError(
                self.name,
                text,
                status_code=status,
                retryable=not quota_error,
            ) from exc

    async def close(self):
        if self._client is not None:
            close = getattr(self._client, "close", None)
            if close:
                result = close()
                if hasattr(result, "__await__"):
                    await result
