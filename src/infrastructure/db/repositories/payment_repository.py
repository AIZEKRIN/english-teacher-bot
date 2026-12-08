"""Репозиторий платежей Telegram Stars."""
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from src.infrastructure.db.models.payment_orm import PaymentORM


class PaymentRepository:
    def __init__(self, session):
        self._session = session

    async def get_by_charge_id(self, telegram_charge_id: str) -> PaymentORM | None:
        result = await self._session.execute(
            select(PaymentORM).where(PaymentORM.telegram_charge_id == telegram_charge_id)
        )
        return result.scalar_one_or_none()

    async def record(
        self,
        user_id: int,
        telegram_charge_id: str,
        invoice_payload: str,
        amount_stars: int,
        days: int,
    ) -> bool:
        """Фиксирует оплату. False — платёж уже обработан (идемпотентность).

        Уникальность telegram_charge_id/invoice_payload защищает от двойных
        списаний даже при конкурентной доставке successful_payment.
        """
        payment = PaymentORM(
            user_id=user_id,
            telegram_charge_id=telegram_charge_id,
            invoice_payload=invoice_payload,
            amount_stars=amount_stars,
            days=days,
        )
        try:
            async with self._session.begin_nested():
                self._session.add(payment)
                await self._session.flush()
        except IntegrityError:
            return False
        return True

    async def stats(self) -> dict:
        """Сводка для админки: количество покупок и заработанные звёзды."""
        result = await self._session.execute(
            select(
                func.count(PaymentORM.id),
                func.coalesce(func.sum(PaymentORM.amount_stars), 0),
                func.count(func.distinct(PaymentORM.user_id)),
            ).where(PaymentORM.status == "paid")
        )
        count, stars, buyers = result.one()
        return {"purchases": int(count), "stars_earned": int(stars), "unique_buyers": int(buyers)}
