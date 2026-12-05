"""Backward-compatible AI facade backed by a health-aware Ollama/Gemini/OpenAI router."""
from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

from src.infrastructure.ai.ai_router import AIRouter, ProviderAdapter
from src.infrastructure.ai.ai_types import ProviderState
from src.infrastructure.ai.providers import OllamaProvider, OpenAICompatibleProvider
from src.infrastructure.config.settings import Settings

logger = logging.getLogger(__name__)


class AIClient:
    """Stable application API; provider selection is hidden behind AIRouter."""

    def __init__(self, settings: Settings):
        self._settings = settings
        self._ollama = OllamaProvider(settings)
        # RouterAI — приоритетный облачный провайдер (OpenAI-совместимый).
        # Прокси намеренно None: хостинг в РФ, Tor/прокси только сломает доступ.
        self._routerai = OpenAICompatibleProvider(
            "routerai", settings,
            api_key=settings.routerai_api_key,
            base_url=settings.routerai_base_url,
            model=settings.routerai_model,
            proxy=None,
            smart_model=settings.routerai_smart_model,
        )
        self._gemini = OpenAICompatibleProvider(
            "gemini", settings,
            api_key=settings.gemini_api_key,
            base_url=settings.gemini_base_url,
            model=settings.gemini_model,
            proxy=settings.effective_gemini_proxy,
        )
        self._openai = OpenAICompatibleProvider(
            "openai", settings,
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
            model=settings.openai_model,
            proxy=settings.effective_openai_proxy,
        )
        adapters = [
            ProviderAdapter(
                "routerai",
                ProviderState(settings.routerai_enabled, self._routerai.configured),
                self._routerai.chat,
                self._routerai.health,
            ),
            ProviderAdapter(
                "ollama",
                ProviderState(settings.ollama_enabled, bool(settings.ollama_host and (settings.ollama_fast_model or settings.ollama_model))),
                self._ollama.chat,
                self._ollama.health,
            ),
            ProviderAdapter(
                "gemini",
                ProviderState(settings.gemini_enabled, self._gemini.configured),
                self._gemini.chat,
                self._gemini.health,
            ),
            ProviderAdapter(
                "openai",
                ProviderState(settings.openai_enabled, self._openai.configured),
                self._openai.chat,
                self._openai.health,
            ),
        ]
        primary = settings.ai_primary_provider if settings.ai_provider == "auto" else settings.ai_provider
        self._router = AIRouter(
            primary=primary,
            fallback_enabled=settings.ai_fallback_enabled,
            cooldown_seconds=settings.ai_fallback_cooldown,
            adapters=adapters,
        )

    async def chat(self, messages: List[Dict[str, Any]], temperature: float = 0.7, max_tokens: int = 500) -> str:
        if not self._settings.ai_enabled:
            raise RuntimeError("AI отключён настройкой AI_ENABLED=false")
        result = await self._router.chat(messages, temperature=temperature, max_tokens=max_tokens)
        return result.text

    async def _chat_with_usage(
        self, messages: List[Dict[str, Any]], temperature: float, max_tokens: int
    ) -> dict[str, Any]:
        if not self._settings.ai_enabled:
            raise RuntimeError("AI отключён настройкой AI_ENABLED=false")
        result = await self._router.chat(
            messages, temperature=temperature, max_tokens=max_tokens
        )
        return {
            "text": result.text,
            "provider": result.provider,
            "model": result.model or result.provider,
            "input_tokens": result.input_tokens,
            "output_tokens": result.output_tokens,
            "latency_ms": result.latency_ms,
        }

    async def free_chat_with_usage(
        self, user_text: str, history: Optional[List[Dict]] = None
    ) -> dict[str, Any]:
        system = (
            "Ты — дружелюбный репетитор по английскому языку. "
            "Отвечай на вопросы ученика: грамматика, лексика, произношение, перевод. "
            "Объясняй понятно, с примерами. Отвечай на том языке, на котором пишет ученик "
            "(русский, английский или любой другой), но примеры давай на английском. "
            "Будь терпеливым и поощряй ученика. "
            "ВАЖНО: твои текстовые ответы автоматически озвучиваются ботом и отправляются "
            "голосом. Никогда не говори, что ты не умеешь отправлять аудио или голосовые — "
            "бот делает это за тебя."
        )
        messages = [{"role": "system", "content": system}]
        if history:
            messages.extend(history)
        messages.append({"role": "user", "content": user_text})
        return await self._chat_with_usage(messages, temperature=0.7, max_tokens=500)

    async def free_chat(self, user_text: str, history: Optional[List[Dict]] = None) -> str:
        return (await self.free_chat_with_usage(user_text, history))["text"]

    async def check_essay_with_usage(self, text: str) -> dict[str, Any]:
        # Plain-text формат: ответ экранируется на стороне хендлера (HTML parse_mode),
        # поэтому не просим модель возвращать HTML-теги.
        system = (
            "Ты — эксперт по английскому языку. Проверь эссе ученика.\n"
            "Оцени: 1) Грамматика 2) Лексика 3) Стиль и связность 4) Уровень (A1-C2)\n\n"
            "Дай конкретные советы. Формат (обычный текст, без HTML и markdown):\n"
            "📊 Оценка уровня: ...\n"
            "❌ Ошибки: ...\n"
            "💡 Советы: ..."
        )
        return await self._chat_with_usage(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": f"Проверь это эссе:\n\n{text}"},
            ],
            temperature=0.5,
            max_tokens=800,
        )

    async def check_essay(self, text: str) -> str:
        return (await self.check_essay_with_usage(text))["text"]

    async def roleplay_with_usage(
        self, scene_prompt: str, user_message: str, history: Optional[List[Dict]] = None
    ) -> dict[str, Any]:
        scene_prompt += (
            "\n\nОтвечай на языке ученика (любой язык). Твои ответы автоматически "
            "озвучиваются ботом — никогда не говори, что не умеешь отправлять аудио."
        )
        messages = [{"role": "system", "content": scene_prompt}]
        if history:
            messages.extend(history)
        messages.append({"role": "user", "content": user_message})
        return await self._chat_with_usage(messages, temperature=0.7, max_tokens=500)

    async def roleplay(
        self, scene_prompt: str, user_message: str, history: Optional[List[Dict]] = None
    ) -> str:
        return (await self.roleplay_with_usage(scene_prompt, user_message, history))["text"]

    async def generate_lesson(self, topic: str, level: str = "A2") -> Optional[Dict]:
        system = (
            f"Ты — опытный преподаватель английского. Создай урок на тему «{topic}» "
            f"для уровня {level}.\n\n"
            'Верни ТОЛЬКО JSON без объяснений:\n'
            '{"title":"...","content":"...","tests":[{"question":"...","options":[...],"correct":0,"explanation":"..."}]}'
        )
        try:
            response = await self.chat([
                {"role": "system", "content": system},
                {"role": "user", "content": f"Создай урок по теме «{topic}» для уровня {level}"},
            ], temperature=0.7, max_tokens=1500)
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
        await self._ollama.close()
        await self._gemini.close()
        await self._openai.close()
