"""AI facade: единственный провайдер RouterAI (облако, OpenAI-совместимый).

Ollama/Gemini/OpenAI удалены как неиспользуемые на VPS. Роутер сохранён
для cooldown/billing-логики и статистики; fallback'ов больше нет.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from src.infrastructure.ai.ai_router import AIRouter, ProviderAdapter
from src.infrastructure.ai.ai_types import ProviderState
from src.infrastructure.ai.prompts import LEGACY_LESSON_SCHEMA, build_system_prompt
from src.infrastructure.ai.providers import OpenAICompatibleProvider
from src.infrastructure.ai.safety import apply_output_guard, wrap_untrusted
from src.infrastructure.config.settings import Settings

logger = logging.getLogger(__name__)


class AIClient:
    """Stable application API; provider selection is hidden behind AIRouter."""

    def __init__(self, settings: Settings):
        self._settings = settings
        # RouterAI — единственный провайдер. Прокси не нужен (хостинг в РФ).
        self._routerai = OpenAICompatibleProvider(
            "routerai", settings,
            api_key=settings.routerai_api_key,
            base_url=settings.routerai_base_url,
            model=settings.routerai_model,
            proxy=None,
            smart_model=settings.routerai_smart_model,
        )
        adapters = [
            ProviderAdapter(
                "routerai",
                ProviderState(settings.routerai_enabled, self._routerai.configured),
                self._routerai.chat,
                self._routerai.health,
            ),
        ]
        self._router = AIRouter(
            primary="routerai",
            fallback_enabled=False,
            cooldown_seconds=settings.ai_fallback_cooldown,
            adapters=adapters,
        )

    async def _request(
        self,
        messages: list[dict[str, Any]],
        *,
        temperature: float,
        max_tokens: int,
        mode: str = "",
    ) -> dict[str, Any]:
        """Единственная точка вызова провайдера: здесь применяется output guard.

        Все публичные методы (chat, free_chat, essay, roleplay, уроки) обязаны
        идти через этот метод. Иначе защита снова станет выборочной: раньше
        guard стоял только в _chat_with_usage, а chat() и генерация уроков
        проходили мимо него.
        """
        if not self._settings.ai_enabled:
            raise RuntimeError("AI отключён настройкой AI_ENABLED=false")
        result = await self._router.chat(
            messages, temperature=temperature, max_tokens=max_tokens
        )
        text, flagged = apply_output_guard(result.text, mode=mode)
        if flagged:
            logger.warning("AI: ответ заменён output guard (mode=%s)", mode or "-")
        return {
            "text": text,
            "provider": result.provider,
            "model": result.model or result.provider,
            "input_tokens": result.input_tokens,
            "output_tokens": result.output_tokens,
            "latency_ms": result.latency_ms,
        }

    async def chat(
        self,
        messages: list[dict[str, Any]],
        temperature: float = 0.7,
        max_tokens: int = 500,
        *,
        mode: str = "",
    ) -> str:
        result = await self._request(
            messages, temperature=temperature, max_tokens=max_tokens, mode=mode
        )
        return result["text"]

    async def _chat_with_usage(
        self,
        messages: list[dict[str, Any]],
        temperature: float,
        max_tokens: int,
        *,
        mode: str = "",
    ) -> dict[str, Any]:
        return await self._request(
            messages, temperature=temperature, max_tokens=max_tokens, mode=mode
        )

    async def free_chat_with_usage(
        self,
        user_text: str,
        history: list[dict] | None = None,
        *,
        safety_reminder: bool = False,
    ) -> dict[str, Any]:
        system = build_system_prompt("free_chat", safety_reminder=safety_reminder)
        messages = [{"role": "system", "content": system}]
        if history:
            messages.extend(history)
        messages.append({"role": "user", "content": user_text})
        return await self._chat_with_usage(
            messages, temperature=0.5, max_tokens=500, mode="free_chat"
        )

    async def free_chat(self, user_text: str, history: list[dict] | None = None) -> str:
        return (await self.free_chat_with_usage(user_text, history))["text"]

    async def check_essay_with_usage(
        self, text: str, *, safety_reminder: bool = False
    ) -> dict[str, Any]:
        system = build_system_prompt("essay", safety_reminder=safety_reminder)
        return await self._chat_with_usage(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": f"Проверь это эссе:\n\n{text}"},
            ],
            temperature=0.4,
            max_tokens=800,
            mode="essay",
        )

    async def check_essay(self, text: str) -> str:
        return (await self.check_essay_with_usage(text))["text"]

    async def roleplay_with_usage(
        self,
        scene_prompt: str,
        user_message: str,
        history: list[dict] | None = None,
        *,
        safety_reminder: bool = False,
    ) -> dict[str, Any]:
        system = build_system_prompt(
            "roleplay", scene_prompt=scene_prompt, safety_reminder=safety_reminder
        )
        messages = [{"role": "system", "content": system}]
        if history:
            messages.extend(history)
        messages.append({"role": "user", "content": user_message})
        return await self._chat_with_usage(
            messages, temperature=0.6, max_tokens=500, mode="roleplay"
        )

    async def roleplay(
        self, scene_prompt: str, user_message: str, history: list[dict] | None = None
    ) -> str:
        return (await self.roleplay_with_usage(scene_prompt, user_message, history))["text"]

    async def generate_lesson(self, topic: str, level: str = "A2") -> dict | None:
        system = build_system_prompt(
            "lesson", topic=topic, level=level, schema=LEGACY_LESSON_SCHEMA
        )
        try:
            safe_topic = wrap_untrusted(topic, "TOPIC", 200)
            response = await self.chat([
                {"role": "system", "content": system},
                {"role": "user", "content": f"Создай урок по теме:\n{safe_topic}\nдля уровня {level}"},
            ], temperature=0.7, max_tokens=1500, mode="lesson")
            start, end = response.find("{"), response.rfind("}") + 1
            if start == -1:
                raise ValueError("JSON not found")
            data = json.loads(response[start:end])
            if not isinstance(data.get("title"), str) or not data["title"].strip():
                raise ValueError("Invalid title")
            if not isinstance(data.get("content"), str) or not data["content"].strip():
                raise ValueError("Invalid content")
            tests = data.get("tests")
            if not isinstance(tests, list) or not tests or len(tests) > 30:
                raise ValueError("Invalid tests")
            for item in tests:
                options, correct = item.get("options"), item.get("correct")
                if not isinstance(item, dict) or not isinstance(item.get("question"), str) or not isinstance(options, list):
                    raise ValueError("Invalid test item")
                if not 2 <= len(options) <= 6 or not isinstance(correct, int) or not 0 <= correct < len(options):
                    raise ValueError("Invalid test options")
            return data
        except Exception as exc:
            logger.error("Lesson generation failed: %s", exc)
            return None

    async def health_snapshot(self, *, force: bool = False) -> dict[str, dict[str, Any]]:
        return await self._router.health(force=force)

    async def update_routerai(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        smart_model: str | None = None,
    ) -> None:
        """Runtime-смена ключа/модели RouterAI (админка) без перезапуска.

        Обновляет провайдер и состояние роутера: configured пересчитывается,
        cooldown/billing-блокировки сбрасываются — новый ключ должен получить
        шанс сразу.
        """
        await self._routerai.update_credentials(api_key=api_key, model=model, smart_model=smart_model)
        adapter = self._router.adapters.get("routerai")
        if adapter is not None:
            adapter.state.configured = self._routerai.configured
            adapter.state.cooldown_until = 0.0
            adapter.state.blocked_reason = None
            adapter.state.last_error = None
        logger.info(
            "AI: RouterAI обновлён runtime (model=%s, configured=%s)",
            self._routerai.model,
            self._routerai.configured,
        )

    def router_snapshot(self) -> dict[str, Any]:
        return self._router.snapshot()

    async def close(self) -> None:
        await self._routerai.close()
