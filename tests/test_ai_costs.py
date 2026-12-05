"""Тесты учёта расходов ИИ: прайсинг, запись стоимости, агрегация, TTS."""
from datetime import UTC, datetime, timedelta

import pytest

from src.application.services.ai_pricing_service import AIPricingService, DEFAULT_PRICES
from src.application.services.ai_service import AIService
from src.infrastructure.config.settings import Settings

pytestmark = pytest.mark.asyncio


def _settings(**kw) -> Settings:
    return Settings(bot_token="test", _env_file=None, **kw)


async def test_chat_cost_calculation(uow):
    pricing = AIPricingService(uow)
    # gpt-4o-mini: 16.26 in / 65.03 out за млн.
    cost = await pricing.chat_cost("openai/gpt-4o-mini", 1000, 500)
    expected = (1000 * 16.26 + 500 * 65.03) / 1_000_000
    assert abs(cost - expected) < 1e-6


async def test_tts_cost_per_char(uow):
    pricing = AIPricingService(uow)
    cost = await pricing.tts_cost("hexgrad/kokoro-82m", 500)
    assert abs(cost - 500 * 107.31 / 1_000_000) < 1e-6


async def test_unknown_model_falls_back_to_gpt4o_mini(uow):
    pricing = AIPricingService(uow)
    cost = await pricing.chat_cost("some/unknown-model", 1000, 0)
    assert cost > 0  # не ноль — считаем по дефолтной цене, не теряем расход


async def test_record_success_writes_cost_and_model(uow):
    class FakeClient:
        pass
    svc = AIService(FakeClient(), uow, _settings())
    await svc.record_success(100, input_tokens=1000, output_tokens=500, model="openai/gpt-4o-mini")
    row = await uow.ai_usage.get_today(100)
    assert row.requests == 1
    assert row.model == "openai/gpt-4o-mini"
    assert row.cost_rub > 0


async def test_record_tts_no_quota_charge(uow):
    class FakeClient:
        pass
    svc = AIService(FakeClient(), uow, _settings())
    await svc.record_tts(100, 400)
    row = await uow.ai_usage.get_today(100)
    assert row.requests == 0  # озвучка НЕ списывает квоту
    assert row.tts_chars == 400
    assert row.cost_rub > 0


async def test_totals_aggregation(uow):
    class FakeClient:
        pass
    svc = AIService(FakeClient(), uow, _settings())
    await svc.record_success(1, input_tokens=1000, output_tokens=500, model="openai/gpt-4o-mini")
    await svc.record_success(2, input_tokens=2000, output_tokens=800, model="anthropic/claude-haiku-4.5")
    await svc.record_tts(1, 300)
    totals = await uow.ai_usage.totals_since(datetime.now(UTC) - timedelta(hours=1))
    assert totals["requests"] == 2
    assert totals["tts_chars"] == 300
    assert totals["cost_rub"] > 0
    models = {r["model"] for r in totals["by_model"]}
    assert "openai/gpt-4o-mini" in models
    assert "anthropic/claude-haiku-4.5" in models


async def test_prices_cache_roundtrip(uow):
    pricing = AIPricingService(uow)
    async with uow:
        import json, time
        await uow.app_settings.set("ai_prices_json", json.dumps({
            "ts": time.time(), "prices": {"openai/gpt-4o-mini": {"in": 10.0, "out": 20.0}},
        }))
    prices = await pricing.get_prices()
    assert prices["openai/gpt-4o-mini"]["in"] == 10.0
    age = await pricing.prices_age_hours()
    assert age is not None and age < 1