"""Прайсинг ИИ: цены RouterAI (₽/млн токенов) + расчёт стоимости запросов.

Цены кэшируются в app_settings и обновляются из публичного каталога
https://routerai.ru/api/v1/models (кнопка в админке или устаревание >24ч).
Дефолты — снимок каталога на момент внедрения.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
import urllib.request

from src.application.unit_of_work import UnitOfWork

logger = logging.getLogger(__name__)

PRICES_KEY = "ai_prices_json"
PRICES_TTL_SECONDS = 24 * 3600
CATALOG_URL = "https://routerai.ru/api/v1/models"

# ₽ за 1 млн токенов (input, output). TTS-модели: ₽ за 1 млн символов (input).
DEFAULT_PRICES: dict[str, dict[str, float]] = {
    "openai/gpt-4o-mini": {"in": 16.26, "out": 65.03},
    "anthropic/claude-haiku-4.5": {"in": 108.39, "out": 541.96},
    "deepseek/deepseek-chat": {"in": 34.69, "out": 96.47},
    "hexgrad/kokoro-82m": {"in": 107.31, "out": 0.0},  # за символы
    "ollama": {"in": 0.0, "out": 0.0},  # локальная — бесплатно
}

TTS_MODELS = {"hexgrad/kokoro-82m"}


class AIPricingService:
    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    async def get_prices(self) -> dict:
        raw = await self._uow.app_settings.get(PRICES_KEY)
        if raw:
            try:
                data = json.loads(raw)
                if isinstance(data, dict) and data.get("prices"):
                    return data["prices"]
            except ValueError:
                logger.warning("PRICING: битый кэш цен, используем дефолты")
        return DEFAULT_PRICES

    async def prices_age_hours(self) -> float | None:
        raw = await self._uow.app_settings.get(PRICES_KEY)
        if not raw:
            return None
        try:
            ts = json.loads(raw).get("ts", 0)
            return (time.time() - ts) / 3600
        except ValueError:
            return None

    async def refresh_prices(self) -> int:
        """Тянет актуальные цены из каталога RouterAI. Возвращает число моделей."""
        def _fetch() -> dict:
            with urllib.request.urlopen(CATALOG_URL, timeout=30) as resp:
                return json.load(resp)

        data = await asyncio.to_thread(_fetch)
        prices = dict(DEFAULT_PRICES)
        for m in data.get("data", []):
            mid = m.get("id")
            p = m.get("pricing") or {}
            if not mid or not p:
                continue
            prompt = float(p.get("prompt") or 0)
            completion = float(p.get("completion") or 0)
            if prompt <= 0 and completion <= 0:
                continue
            # API отдаёт ₽ за токен; храним ₽ за млн.
            prices[mid] = {"in": prompt * 1_000_000, "out": completion * 1_000_000}
        async with self._uow:
            await self._uow.app_settings.set(PRICES_KEY, json.dumps({"ts": time.time(), "prices": prices}))
        logger.info("PRICING: цены обновлены из каталога (%d моделей)", len(prices))
        return len(prices)

    async def chat_cost(self, model: str | None, input_tokens: int, output_tokens: int) -> float:
        prices = await self.get_prices()
        p = prices.get(model or "", DEFAULT_PRICES["openai/gpt-4o-mini"])
        return round(
            (input_tokens * p.get("in", 0) + output_tokens * p.get("out", 0)) / 1_000_000, 6
        )

    async def tts_cost(self, model: str, chars: int) -> float:
        prices = await self.get_prices()
        p = prices.get(model, DEFAULT_PRICES["hexgrad/kokoro-82m"])
        return round(chars * p.get("in", 0) / 1_000_000, 6)
