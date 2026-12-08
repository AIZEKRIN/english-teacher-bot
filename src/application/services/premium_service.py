"""Premium-подписка: единая логика выдачи/продления и цена из runtime-настроек.

Используется и ручной выдачей из админки, и оплатой Telegram Stars.
Цена хранится в app_settings (key='premium_price_stars') и меняется
из админки без перезапуска; дефолт — из Settings/.env.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from src.application.unit_of_work import UnitOfWork
from src.infrastructure.config.settings import Settings

logger = logging.getLogger(__name__)

PRICE_KEY = "premium_price_stars"


class PremiumService:
    def __init__(self, uow: UnitOfWork, settings: Settings) -> None:
        self._uow = uow
        self._settings = settings

    # ---------- цена ----------

    async def get_price(self) -> int:
        """Актуальная цена в звёздах: БД → дефолт из настроек."""
        raw = await self._uow.app_settings.get(PRICE_KEY)
        if raw is not None:
            try:
                price = int(raw)
                if price > 0:
                    return price
            except ValueError:
                logger.warning("PREMIUM: некорректная цена в app_settings: %r", raw)
        return self._settings.premium_price_stars

    async def set_price(self, price: int) -> None:
        if price <= 0 or price > 100_000:
            raise ValueError("Цена должна быть от 1 до 100000 звёзд")
        async with self._uow:
            await self._uow.app_settings.set(PRICE_KEY, str(price))
        logger.info("PREMIUM: цена изменена на %d ⭐", price)

    # ---------- выдача / продление ----------

    async def grant(self, user_id: int, days: int) -> datetime | None:
        """Выдаёт/продлевает premium. None — пользователь не найден.

        Продление считается от текущего срока, если он ещё активен.
        """
        if days <= 0:
            raise ValueError("days must be positive")
        async with self._uow:
            user = await self._uow.users.get_by_telegram_id(user_id)
            if user is None:
                return None
            now = datetime.now(UTC)
            current_until = user.premium_until
            if current_until is not None and current_until.tzinfo is None:
                current_until = current_until.replace(tzinfo=UTC)
            base = current_until if (user.is_premium and current_until and current_until > now) else now
            until = base + timedelta(days=days)
            await self._uow.users.set_premium(user_id, until)
        return until

    async def is_active(self, user_id: int) -> bool:
        user = await self._uow.users.get_by_telegram_id(user_id)
        if user is None or not user.is_premium:
            return False
        until = user.premium_until
        if until is None:
            return True
        if until.tzinfo is None:
            until = until.replace(tzinfo=UTC)
        return until > datetime.now(UTC)

    # ---------- оплата Stars ----------

    async def fulfill_payment(
        self,
        user_id: int,
        telegram_charge_id: str,
        invoice_payload: str,
        amount_stars: int,
        days: int,
    ) -> dict:
        """Идемпотентная обработка успешной оплаты.

        Повторный successful_payment с тем же charge_id не выдаёт
        premium второй раз (уникальный ключ в payments).
        """
        async with self._uow:
            recorded = await self._uow.payments.record(
                user_id=user_id,
                telegram_charge_id=telegram_charge_id,
                invoice_payload=invoice_payload,
                amount_stars=amount_stars,
                days=days,
            )
        if not recorded:
            logger.info("PREMIUM: платёж %s уже обработан, пропуск", telegram_charge_id)
            return {"duplicate": True}

        until = await self.grant(user_id, days)
        if until is None:
            return {"error": "Пользователь не найден"}
        logger.info("PREMIUM: оплата %d ⭐ от %d, premium до %s", amount_stars, user_id, until)
        return {"duplicate": False, "premium_until": until, "days": days}

    async def stats(self) -> dict:
        return await self._uow.payments.stats()
