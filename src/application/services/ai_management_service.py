"""Управление ИИ из админки: ключ/модель RouterAI в app_settings (БД → .env fallback).

Приоритет: значение из app_settings → значение из Settings/.env.
Изменения применяются к живому AIClient без перезапуска бота.
"""

from __future__ import annotations

import logging

from src.application.unit_of_work import UnitOfWork
from src.infrastructure.ai.ai_client import AIClient
from src.infrastructure.config.settings import Settings

logger = logging.getLogger(__name__)

KEY_API_KEY = "routerai_api_key"
KEY_MODEL = "routerai_model"

# Популярные модели для быстрого выбора в админке.
POPULAR_MODELS: list[tuple[str, str]] = [
    ("openai/gpt-4o-mini", "GPT-4o mini (быстрая, дешёвая)"),
    ("deepseek/deepseek-chat", "DeepSeek Chat (баланс цена/качество)"),
    ("anthropic/claude-haiku-4.5", "Claude Haiku 4.5 (умная)"),
]


class AIManagementService:
    def __init__(self, uow: UnitOfWork, settings: Settings, ai_client: AIClient) -> None:
        self._uow = uow
        self._settings = settings
        self._ai = ai_client

    async def effective_api_key(self) -> str | None:
        raw = await self._uow.app_settings.get(KEY_API_KEY)
        if raw and raw.strip():
            return raw.strip()
        return self._settings.routerai_api_key

    async def effective_model(self) -> str:
        raw = await self._uow.app_settings.get(KEY_MODEL)
        if raw and raw.strip():
            return raw.strip()
        return self._settings.routerai_model

    async def status(self) -> dict:
        key = await self.effective_api_key()
        key_source = "БД (админка)" if await self._uow.app_settings.get(KEY_API_KEY) else ".env"
        model = await self.effective_model()
        model_source = "БД (админка)" if await self._uow.app_settings.get(KEY_MODEL) else ".env"
        masked = None
        if key:
            masked = (key[:6] + "…" + key[-4:]) if len(key) > 12 else "*" * len(key)
        return {
            "provider": "RouterAI",
            "base_url": self._settings.routerai_base_url,
            "model": model,
            "model_source": model_source,
            "key_configured": bool(key),
            "key_source": key_source if key else None,
            "key_masked": masked,
            "enabled": self._settings.routerai_enabled,
        }

    async def set_api_key(self, raw_key: str) -> None:
        key = (raw_key or "").strip()
        if len(key) < 10 or any(ch.isspace() for ch in key):
            raise ValueError(
                "Ключ выглядит некорректно: нужен непустой токен без пробелов (от 10 символов)."
            )
        async with self._uow:
            await self._uow.app_settings.set(KEY_API_KEY, key)
        # Применяем к живому клиенту немедленно (пересоздание HTTP-клиента).
        await self._ai.update_routerai(api_key=key)
        logger.info("AI_MGMT: RouterAI API-ключ обновлён из админки")

    async def set_model(self, model: str) -> None:
        model = (model or "").strip()
        if not model or "/" not in model or any(ch.isspace() for ch in model):
            raise ValueError("Модель должна быть вида provider/model, например openai/gpt-4o-mini.")
        async with self._uow:
            await self._uow.app_settings.set(KEY_MODEL, model)
        await self._ai.update_routerai(model=model)
        logger.info("AI_MGMT: модель RouterAI изменена на %s", model)

    async def reset_to_env(self) -> None:
        """Сброс обоих ключей к значениям из .env (удаляем записи из БД)."""
        async with self._uow:
            await self._uow.app_settings.delete(KEY_API_KEY)
            await self._uow.app_settings.delete(KEY_MODEL)
        await self._ai.update_routerai(
            api_key=self._settings.routerai_api_key or "",
            model=self._settings.routerai_model,
        )
        logger.info("AI_MGMT: настройки RouterAI сброшены к .env")

    async def apply_db_overrides(self) -> None:
        """Вызывается при старте: накладываем значения из БД поверх .env."""
        key = await self._uow.app_settings.get(KEY_API_KEY)
        model = await self._uow.app_settings.get(KEY_MODEL)
        if (key and key.strip()) or (model and model.strip()):
            await self._ai.update_routerai(
                api_key=(key or "").strip() or None,
                model=(model or "").strip() or None,
            )
            logger.info("AI_MGMT: применены настройки RouterAI из БД (model=%s)", model or "—")
