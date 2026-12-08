"""Тесты монетизации: PremiumService, идемпотентность платежей, runtime-цена."""
from datetime import UTC, datetime, timedelta

import pytest

from src.application.services.premium_service import PremiumService
from src.infrastructure.config.settings import Settings

pytestmark = pytest.mark.asyncio

USER_ID = 200


def _settings() -> Settings:
    return Settings(bot_token="test", _env_file=None)


@pytest.fixture
def premium(uow) -> PremiumService:
    return PremiumService(uow, _settings())


async def _register(user_service, user_id=USER_ID):
    await user_service.register(user_id, "u", "U")


# ─── Цена: БД → дефолт, смена без рестарта ───

async def test_price_default_from_settings(premium):
    assert await premium.get_price() == 500


async def test_price_change_persisted(premium, uow):
    await premium.set_price(777)
    # Новый экземпляр сервиса (как после нового апдейта) видит новую цену.
    fresh = PremiumService(uow, _settings())
    assert await fresh.get_price() == 777


async def test_price_validation(premium):
    with pytest.raises(ValueError):
        await premium.set_price(0)
    with pytest.raises(ValueError):
        await premium.set_price(-10)


# ─── Выдача / продление ───

async def test_grant_sets_premium(premium, user_service):
    await _register(user_service)
    until = await premium.grant(USER_ID, 30)
    assert until is not None
    assert await premium.is_active(USER_ID) is True
    expected = datetime.now(UTC) + timedelta(days=30)
    assert abs((until - expected).total_seconds()) < 60


async def test_grant_extends_active(premium, user_service):
    await _register(user_service)
    first = await premium.grant(USER_ID, 30)
    second = await premium.grant(USER_ID, 30)
    assert timedelta(days=29) < second - first < timedelta(days=31)


async def test_grant_unknown_user(premium):
    assert await premium.grant(999, 30) is None


async def test_expired_premium_not_active(premium, uow, user_service):
    await _register(user_service)
    past = datetime.now(UTC) - timedelta(days=1)
    async with uow:
        await uow.users.set_premium(USER_ID, past)
    assert await premium.is_active(USER_ID) is False


# ─── Оплата: идемпотентность ───

async def test_fulfill_payment_grants_and_records(premium, uow, user_service):
    await _register(user_service)
    result = await premium.fulfill_payment(
        user_id=USER_ID, telegram_charge_id="charge_1",
        invoice_payload="premium:200:abc", amount_stars=500, days=30,
    )
    assert result["duplicate"] is False
    assert await premium.is_active(USER_ID) is True
    stats = await premium.stats()
    assert stats == {"purchases": 1, "stars_earned": 500, "unique_buyers": 1}


async def test_duplicate_charge_id_no_double_grant(premium, uow, user_service):
    await _register(user_service)
    first = await premium.fulfill_payment(USER_ID, "charge_1", "p:200:a", 500, 30)
    second = await premium.fulfill_payment(USER_ID, "charge_1", "p:200:a", 500, 30)
    assert first["duplicate"] is False
    assert second["duplicate"] is True
    # Срок не продлился повторно: ~30 дней, не 60.
    user = await user_service.get_user(USER_ID)
    remaining = user.premium_until.replace(tzinfo=UTC) - datetime.now(UTC)
    assert remaining < timedelta(days=31)
    stats = await premium.stats()
    assert stats["purchases"] == 1 and stats["stars_earned"] == 500


async def test_two_purchases_extend_and_sum(premium, user_service):
    await _register(user_service)
    await premium.fulfill_payment(USER_ID, "c1", "p:200:a", 500, 30)
    await premium.fulfill_payment(USER_ID, "c2", "p:200:b", 500, 30)
    user = await user_service.get_user(USER_ID)
    remaining = user.premium_until.replace(tzinfo=UTC) - datetime.now(UTC)
    assert timedelta(days=59) < remaining < timedelta(days=61)
    stats = await premium.stats()
    assert stats["purchases"] == 2 and stats["stars_earned"] == 1000 and stats["unique_buyers"] == 1
