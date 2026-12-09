"""Тесты прайсинга ИИ: кэш цен, возраст кэша, refresh из каталога, расчёт.

Покрываем непокрытые ветки: чтение/битый кэш, фолбэк на дефолты,
обновление цен из каталога RouterAI (сеть подменена) и незнакомая модель.
"""
import json
import time

import pytest

from src.application.services import ai_pricing_service as PRICING
from src.application.services.ai_pricing_service import AIPricingService

pytestmark = pytest.mark.asyncio


async def test_get_prices_default_when_no_cache(uow):
    prices = await AIPricingService(uow).get_prices()
    assert prices["openai/gpt-4o-mini"]["in"] == 16.26


async def test_get_prices_reads_valid_cache(uow):
    svc = AIPricingService(uow)
    async with uow:
        await uow.app_settings.set(
            PRICING.PRICES_KEY,
            json.dumps({"ts": 1, "prices": {"m": {"in": 1.0, "out": 2.0}}}),
        )
    assert await svc.get_prices() == {"m": {"in": 1.0, "out": 2.0}}


async def test_get_prices_corrupted_cache_falls_back(uow):
    svc = AIPricingService(uow)
    async with uow:
        await uow.app_settings.set(PRICING.PRICES_KEY, "not-json")
    prices = await svc.get_prices()
    assert "openai/gpt-4o-mini" in prices


async def test_prices_age_hours(uow):
    svc = AIPricingService(uow)
    assert await svc.prices_age_hours() is None  # пустой кэш
    async with uow:
        await uow.app_settings.set(
            PRICING.PRICES_KEY,
            json.dumps({"ts": time.time() - 7200, "prices": {"m": {}}}),
        )
    age = await svc.prices_age_hours()
    assert 1.9 < age < 2.1  # ~2 часа


async def test_refresh_prices_from_catalog_skips_empty(uow, monkeypatch):
    catalog = {
        "data": [
            {"id": "openai/gpt-4o-mini", "pricing": {"prompt": 0.00001, "completion": 0.00002}},
            {"id": "free/model", "pricing": {"prompt": 0, "completion": 0}},  # пропуск (0/0)
            {"id": "no-pricing"},  # пропуск (нет pricing)
        ]
    }

    async def fake_to_thread(fn, *args, **kwargs):
        return catalog

    monkeypatch.setattr(PRICING.asyncio, "to_thread", fake_to_thread)
    count = await AIPricingService(uow).refresh_prices()

    assert count >= 1
    prices = await AIPricingService(uow).get_prices()
    assert prices["openai/gpt-4o-mini"]["in"] == 10.0  # 0.00001 ₽/токен → ₽/млн


async def test_chat_cost_unknown_model_uses_default(uow):
    cost = await AIPricingService(uow).chat_cost("unknown/model", 1_000_000, 0)
    assert abs(cost - 16.26) < 1e-6
