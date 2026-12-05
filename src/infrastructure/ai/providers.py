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


class OllamaProvider:
    name = "ollama"

    def __init__(self, settings):
        self.settings = settings
        self._session: aiohttp.ClientSession | None = None

    async def _session_get(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            # No proxy: Ollama is deliberately local and must never inherit Telegram/Tor routing.
            connector = aiohttp.TCPConnector()
            self._session = aiohttp.ClientSession(connector=connector, trust_env=False)
        return self._session

    async def health(self) -> bool:
        session = await self._session_get()
        try:
            async with session.get(f"{self.settings.ollama_host}/api/tags", timeout=aiohttp.ClientTimeout(total=3)) as resp:
                if resp.status != 200:
                    return False
                data = await resp.json()
                models = {m.get("name") for m in data.get("models", [])}
                required = {
                    getattr(self.settings, "ollama_fast_model", self.settings.ollama_model),
                    getattr(self.settings, "ollama_smart_model", self.settings.ollama_model),
                }
                return required.issubset(models)
        except Exception:
            return False

    async def chat(self, messages: list[dict[str, Any]], *, temperature: float, max_tokens: int) -> AIResult:
        session = await self._session_get()
        fast_model = getattr(self.settings, "ollama_fast_model", self.settings.ollama_model)
        smart_model = getattr(self.settings, "ollama_smart_model", self.settings.ollama_model)
        model = smart_model if max_tokens >= 700 else fast_model
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "keep_alive": "10m",
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }
        started = time.monotonic()
        try:
            async with session.post(
                f"{self.settings.ollama_host}/api/chat",
                json=payload,
                timeout=aiohttp.ClientTimeout(total=self.settings.ollama_timeout),
            ) as resp:
                if resp.status != 200:
                    text = await resp.text()
                    raise AIProviderError(self.name, f"Ollama HTTP {resp.status}: {text[:300]}", status_code=resp.status)
                data = await resp.json()
                text = data.get("message", {}).get("content", "")
                if not text:
                    raise AIProviderError(self.name, "Ollama returned an empty response")
                return AIResult(
                    text=text,
                    provider=self.name,
                    input_tokens=int(data.get("prompt_eval_count") or 0),
                    output_tokens=int(data.get("eval_count") or 0),
                    latency_ms=int((time.monotonic() - started) * 1000),
                    model=model,
                )
        except AIProviderError:
            raise
        except (aiohttp.ServerTimeoutError, asyncio.TimeoutError) as exc:
            raise AIProviderError(
                self.name,
                f"{type(exc).__name__}: Ollama timeout after {self.settings.ollama_timeout}s",
                retryable=True,
            ) from exc
        except Exception as exc:
            raise AIProviderError(self.name, f"{type(exc).__name__}: {exc}", retryable=True) from exc

    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()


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
        # Опциональная «умная» модель для длинных ответов (эссе, разборы):
        # если max_tokens >= порога — используем её вместо быстрой.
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
        """Runtime-обновление ключа/модели (из админки) без перезапуска бота.

        При смене ключа пересоздаём HTTP-клиент; смена модели — мгновенная.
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
