"""Тесты AIService: квоты (free/premium/admin), учёт usage и TTS, режимы chat/essay/roleplay.

Дополняет test_ai_service.py (проверка контекста): здесь — ветки с usage-клиентом,
отложенное списание, немедленная запись и лимиты дневной квоты.
"""
import pytest

from src.application.services.ai_service import AIService
from src.application.services.premium_service import PremiumService
from src.infrastructure.config.settings import Settings

pytestmark = pytest.mark.asyncio


def _settings(**kw) -> Settings:
    return Settings(bot_token="test", _env_file=None, **kw)


class UsageClient:
    """Клиент с *with_usage — сервис использует его и считает токены."""

    async def free_chat_with_usage(self, message, history=None, *, safety_reminder=False):
        return {"text": "reply", "input_tokens": 10, "output_tokens": 5, "model": "m"}

    async def check_essay_with_usage(self, text, *, safety_reminder=False):
        return {"text": "essay-reply", "input_tokens": 3, "output_tokens": 2, "model": "m"}

    async def roleplay_with_usage(self, prompt, user_message, history=None, *, safety_reminder=False):
        return {"text": "rp-reply", "input_tokens": 1, "output_tokens": 1, "model": "m"}


class PlainClient:
    """Старый клиент без usage-методов — сервис деградирует корректно."""

    async def free_chat(self, message, history=None):
        return "ok"

    async def check_essay(self, text):
        return "essay-ok"

    async def roleplay(self, prompt, user_message, history=None):
        return "rp-ok"


# ─── usage: отложенно / немедленно / фолбэк ───

async def test_chat_defers_usage_when_dict_passed(uow):
    svc = AIService(UsageClient(), uow, _settings())
    usage: dict = {}
    assert await svc.chat("hi", user_id=100, usage=usage) == "reply"
    assert usage["input_tokens"] == 10 and usage["model"] == "m"
    async with uow:
        assert await uow.ai_usage.get_today(100) is None  # ещё не списали


async def test_chat_records_immediately_without_usage_dict(uow):
    svc = AIService(UsageClient(), uow, _settings())
    await svc.chat("hi", user_id=100)
    row = await uow.ai_usage.get_today(100)
    assert row is not None and row.requests == 1 and row.input_tokens == 10


async def test_chat_fallback_without_usage_method():
    svc = AIService(PlainClient(), None, None)
    assert await svc.chat("hi") == "ok"


async def test_check_essay_records_usage(uow):
    svc = AIService(UsageClient(), uow, _settings())
    assert await svc.check_essay("essay", user_id=100) == "essay-reply"
    row = await uow.ai_usage.get_today(100)
    assert row is not None and row.requests == 1


async def test_roleplay_records_usage(uow):
    svc = AIService(UsageClient(), uow, _settings())
    assert await svc.roleplay("☕ Заказ в кафе", "hi", user_id=100) == "rp-reply"
    row = await uow.ai_usage.get_today(100)
    assert row is not None and row.requests == 1


# ─── TTS-учёт ───

async def test_record_tts_counts_chars_only(uow):
    svc = AIService(PlainClient(), uow, _settings())
    await svc.record_tts(100, 500)
    row = await uow.ai_usage.get_today(100)
    assert row is not None and row.tts_chars == 500 and row.requests == 0
    await svc.record_tts(100, 0)  # ноль символов — ничего не пишем
    assert (await uow.ai_usage.get_today(100)).tts_chars == 500


# ─── Квоты ───

async def test_check_quota_no_dependencies_returns():
    svc = AIService(PlainClient(), None, None)
    await svc._check_quota(1)  # без uow/settings — no-op


async def test_quota_free_daily_limit_blocks(uow):
    svc = AIService(UsageClient(), uow, _settings(ai_free_daily_requests=1))
    await svc._check_quota(100)  # 0 < 1 — ок
    await svc.record_success(100)  # requests → 1
    with pytest.raises(RuntimeError, match="лимит AI"):
        await svc._check_quota(100)


async def test_admin_bypasses_free_limit(uow):
    # free=0 заблокировал бы обычного, но админ берёт premium-лимит.
    svc = AIService(UsageClient(), uow, _settings(ai_free_daily_requests=0,
                                                  ai_premium_daily_requests=5, ADMIN_IDS="7"))
    await svc._check_quota(7)


async def test_premium_user_gets_extended_limit(uow, user_service):
    await user_service.register(100, 'u', 'U')
    settings = _settings(ai_free_daily_requests=0, ai_premium_daily_requests=5)
    svc = AIService(UsageClient(), uow, settings)
    with pytest.raises(RuntimeError):
        await svc._check_quota(100)  # без premium free=0 → блок
    await PremiumService(uow, settings).grant(100, 30)
    await svc._check_quota(100)  # premium расширяет лимит → ок
