"""Premium через Telegram Stars (XTR): инвойс, оплата, чек."""
from __future__ import annotations

import logging
import uuid
from html import escape as html_escape

from aiogram import F, Router
from aiogram.types import LabeledPrice, Message, PreCheckoutQuery
from dishka.integrations.aiogram import FromDishka

from src.application.services.premium_service import PremiumService
from src.application.services.champions_league_service import ChampionsLeagueService
from src.infrastructure.config.settings import Settings
from src.presentation.keyboards import main_menu

logger = logging.getLogger(__name__)
router = Router(name="premium")


def _fmt_until(until) -> str:
    return until.strftime("%d.%m.%Y")


@router.message(F.text == "⭐ Купить Premium")
async def premium_offer(
    message: Message,
    premium_service: FromDishka[PremiumService],
    settings: FromDishka[Settings],
    league: FromDishka[ChampionsLeagueService],
) -> None:
    """Показывает актуальную цену (из БД) и отправляет инвойс в звёздах."""
    price = await premium_service.get_price()
    days = settings.premium_days
    active = await premium_service.is_active(message.from_user.id)
    note = "\n\n💎 У тебя уже есть Premium — покупка <b>продлит</b> срок." if active else ""
    # Скидка чемпионам (топ-3 недели): % из настроек Лиги, действует 7 дней.
    discount_note = ""
    league_settings = await league.get_settings()
    discount_percent = league_settings["league_discount_percent"]
    if discount_percent > 0 and await league.has_discount(message.from_user.id):
        discounted = max(1, int(price * (100 - discount_percent) / 100))
        discount_note = f"\n👑 <b>Скидка чемпиона −{discount_percent}%:</b> {discounted} ⭐ вместо {price}!"
        price = discounted

    await message.answer(
        "⭐ <b>Premium-подписка</b>\n\n"
        f"🤖 AI-чат: <b>{settings.ai_premium_daily_requests}</b> запросов в день "
        f"(вместо {settings.ai_free_daily_requests})\n"
        f"📅 Срок: <b>{days} дней</b>\n"
        f"💰 Цена: <b>{price} ⭐</b>{discount_note}{note}",
        parse_mode="HTML",
    )
    # payload связывает инвойс с пользователем; уникальность — в payments.
    payload = f"premium:{message.from_user.id}:{uuid.uuid4().hex}"
    await message.bot.send_invoice(
        chat_id=message.chat.id,
        title="Premium на 30 дней",
        description=(
            f"AI-чат {settings.ai_premium_daily_requests} запросов/день, "
            f"поддержка проекта. Срок: {days} дней."
        ),
        payload=payload,
        provider_token="",  # для XTR не нужен
        currency="XTR",
        prices=[LabeledPrice(label=f"Premium {days} дней", amount=price)],
    )


@router.pre_checkout_query()
async def pre_checkout(
    query: PreCheckoutQuery,
    premium_service: FromDishka[PremiumService],
) -> None:
    """Валидация перед списанием звёзд (ответ обязателен в течение 10 сек)."""
    parts = (query.invoice_payload or "").split(":")
    ok = (
        len(parts) == 3
        and parts[0] == "premium"
        and parts[1].isdigit()
        and int(parts[1]) == query.from_user.id
        and query.currency == "XTR"
    )
    if ok:
        await query.answer(ok=True)
    else:
        logger.warning("PREMIUM: отклонён pre_checkout payload=%r user=%d", query.invoice_payload, query.from_user.id)
        await query.answer(ok=False, error_message="Платёж недействителен. Попробуй ещё раз из меню.")


@router.message(F.successful_payment)
async def successful_payment(
    message: Message,
    premium_service: FromDishka[PremiumService],
    settings: FromDishka[Settings],
) -> None:
    """Выдача Premium + чек. Идемпотентно по telegram_charge_id."""
    payment = message.successful_payment
    result = await premium_service.fulfill_payment(
        user_id=message.from_user.id,
        telegram_charge_id=payment.telegram_payment_charge_id,
        invoice_payload=payment.invoice_payload,
        amount_stars=payment.total_amount,
        days=settings.premium_days,
    )
    if result.get("duplicate"):
        # Повторная доставка того же платежа — premium уже выдан.
        await message.answer("✅ Этот платёж уже обработан. Premium активен!", reply_markup=main_menu())
        return
    if "error" in result:
        logger.error("PREMIUM: оплата получена, но выдача не удалась: %s", result)
        await message.answer(
            "⚠️ Оплата получена, но произошла ошибка при активации. Мы уже разбираемся — напиши администратору.",
            reply_markup=main_menu(),
        )
        return

    await message.answer(
        "🎉 <b>Оплата получена! Спасибо за поддержку!</b>\n\n"
        f"🧾 Чек: <b>{payment.total_amount} ⭐</b>\n"
        f"💎 Premium активен до <b>{_fmt_until(result['premium_until'])}</b>\n"
        f"🤖 Лимит AI-чата: <b>{settings.ai_premium_daily_requests}</b> запросов/день\n\n"
        "Приятного обучения! 🚀",
        reply_markup=main_menu(),
        parse_mode="HTML",
    )