"""Хендлер-тесты Premium (Telegram Stars): инвойс, валидация оплаты, выдача.

Хендлеры вызываются напрямую: фейковые Message/PreCheckoutQuery + подменный
PremiumService. Проверяем цену/скидку в инвойсе, guard pre_checkout и
идемпотентность выдачи в successful_payment.
"""
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.infrastructure.config.settings import Settings
from src.presentation.handlers.premium import (
    pre_checkout,
    premium_offer,
    successful_payment,
)

pytestmark = pytest.mark.asyncio

USER_ID = 100


def _settings() -> Settings:
    return Settings(bot_token="123456:TEST", _env_file=None)


def _premium_service(*, price: int = 100, active: bool = False, fulfill: dict | None = None) -> MagicMock:
    svc = MagicMock()
    svc.get_price = AsyncMock(return_value=price)
    svc.is_active = AsyncMock(return_value=active)
    svc.fulfill_payment = AsyncMock(return_value=fulfill or {
        "duplicate": False, "premium_until": datetime.now(UTC) + timedelta(days=30), "days": 30,
    })
    return svc


def _league(*, discount_percent: int = 0, has_discount: bool = False) -> MagicMock:
    league = MagicMock()
    league.get_settings = AsyncMock(return_value={"league_discount_percent": discount_percent})
    league.has_discount = AsyncMock(return_value=has_discount)
    return league


def _message(user_id: int = USER_ID) -> MagicMock:
    msg = MagicMock()
    msg.from_user = MagicMock(id=user_id)
    msg.chat = MagicMock(id=user_id)
    msg.answer = AsyncMock()
    msg.bot = MagicMock()
    msg.bot.send_invoice = AsyncMock()
    return msg


def _paid_message(user_id: int = USER_ID, *, charge: str = "ch_1",
                  payload: str = "premium:100:abc", amount: int = 100) -> MagicMock:
    msg = _message(user_id)
    msg.successful_payment = SimpleNamespace(
        telegram_payment_charge_id=charge, invoice_payload=payload, total_amount=amount,
    )
    return msg


def _pre_checkout(payload: str, user_id: int = USER_ID, currency: str = "XTR") -> MagicMock:
    query = MagicMock()
    query.invoice_payload = payload
    query.from_user = MagicMock(id=user_id)
    query.currency = currency
    query.answer = AsyncMock()
    return query


# ─── Инвойс ───

async def test_premium_offer_sends_xtr_invoice_with_db_price():
    msg = _message()
    await premium_offer(msg, _premium_service(price=123), _settings(), _league())
    msg.answer.assert_awaited()
    kwargs = msg.bot.send_invoice.await_args.kwargs
    assert kwargs["currency"] == "XTR"
    assert kwargs["prices"][0].amount == 123


async def test_premium_offer_applies_champion_discount():
    msg = _message()
    await premium_offer(msg, _premium_service(price=100), _settings(), _league(discount_percent=20, has_discount=True))
    assert msg.bot.send_invoice.await_args.kwargs["prices"][0].amount == 80


# ─── Валидация оплаты ───

async def test_pre_checkout_accepts_valid_payload():
    query = _pre_checkout("premium:100:abc")
    await pre_checkout(query, MagicMock())
    assert query.answer.await_args.kwargs.get("ok") is True


async def test_pre_checkout_rejects_wrong_user():
    query = _pre_checkout("premium:999:abc", user_id=100)
    await pre_checkout(query, MagicMock())
    assert query.answer.await_args.kwargs.get("ok") is False


async def test_pre_checkout_rejects_bad_currency():
    query = _pre_checkout("premium:100:abc", currency="USD")
    await pre_checkout(query, MagicMock())
    assert query.answer.await_args.kwargs.get("ok") is False


async def test_pre_checkout_rejects_malformed_payload():
    query = _pre_checkout("garbage")
    await pre_checkout(query, MagicMock())
    assert query.answer.await_args.kwargs.get("ok") is False


# ─── Выдача (идемпотентность) ───

async def test_successful_payment_grants_premium():
    msg = _paid_message()
    svc = _premium_service()
    await successful_payment(msg, svc, _settings())
    svc.fulfill_payment.assert_awaited()
    assert any("Оплата получена" in c.args[0] for c in msg.answer.await_args_list)


async def test_successful_payment_duplicate_is_idempotent():
    msg = _paid_message()
    svc = _premium_service(fulfill={"duplicate": True})
    await successful_payment(msg, svc, _settings())
    assert any("уже обработан" in c.args[0] for c in msg.answer.await_args_list)


async def test_successful_payment_error_is_reported():
    msg = _paid_message()
    svc = _premium_service(fulfill={"error": "boom"})
    await successful_payment(msg, svc, _settings())
    assert any("ошибка" in c.args[0] for c in msg.answer.await_args_list)
