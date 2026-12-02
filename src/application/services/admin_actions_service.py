"""Write-операции админ-панели: модерация, premium, XP, рассылки.

AdminService остаётся read-only; все изменения данных — здесь,
каждое действие фиксируется в журнале admin_audit.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from aiogram import Bot
from aiogram.exceptions import TelegramRetryAfter
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.application.services.user_service import UserService
from src.application.unit_of_work import UnitOfWork
from src.infrastructure.config.settings import Settings

logger = logging.getLogger(__name__)

BROADCAST_DELAY_SECONDS = 0.05  # троттлинг: ~20 сообщений/сек, ниже лимита Telegram


class AdminActionsService:
    def __init__(
        self,
        uow: UnitOfWork,
        settings: Settings,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        self._uow = uow
        self._settings = settings
        self._session_factory = session_factory

    # ---------- внутреннее ----------

    def _guard(self, admin_id: int) -> None:
        """Защита на уровне сервиса: write-действия только для админов."""
        if admin_id not in self._settings.admin_ids:
            raise PermissionError("Действие доступно только администраторам")

    async def _audit(self, admin_id: int, action: str, target_user_id: int | None, details: str | None) -> None:
        async with self._uow:
            await self._uow.admin_audit.add(admin_id, action, target_user_id, details)

    async def log_action(self, admin_id: int, action: str, target_user_id: int | None, details: str | None) -> None:
        """Публичная запись в журнал (например, смена цены Premium из хендлера)."""
        self._guard(admin_id)
        await self._audit(admin_id, action, target_user_id, details)

    # ---------- модерация ----------

    async def ban_user(self, admin_id: int, user_id: int) -> dict:
        self._guard(admin_id)
        if user_id in self._settings.admin_ids:
            return {"error": "Нельзя забанить администратора"}
        async with self._uow:
            ok = await self._uow.users.set_banned(user_id, True)
        if not ok:
            return {"error": "Пользователь не найден"}
        await self._audit(admin_id, "ban", user_id, None)
        logger.info("ADMIN: %d забанил %d", admin_id, user_id)
        return {"banned": True, "user_id": user_id}

    async def unban_user(self, admin_id: int, user_id: int) -> dict:
        self._guard(admin_id)
        async with self._uow:
            ok = await self._uow.users.set_banned(user_id, False)
        if not ok:
            return {"error": "Пользователь не найден"}
        await self._audit(admin_id, "unban", user_id, None)
        logger.info("ADMIN: %d разбанил %d", admin_id, user_id)
        return {"banned": False, "user_id": user_id}

    # ---------- premium ----------

    async def grant_premium(self, admin_id: int, user_id: int, days: int) -> dict:
        """Ручная выдача/продление premium через общий PremiumService."""
        self._guard(admin_id)
        if days <= 0 or days > 3650:
            return {"error": "Некорректное число дней (1–3650)"}
        from src.application.services.premium_service import PremiumService

        until = await PremiumService(self._uow, self._settings).grant(user_id, days)
        if until is None:
            return {"error": "Пользователь не найден"}
        await self._audit(admin_id, "grant_premium", user_id, f"days={days}; until={until.isoformat()}")
        logger.info("ADMIN: %d выдал premium %d на %d дней (до %s)", admin_id, user_id, days, until)
        return {"user_id": user_id, "premium_until": until, "days": days}

    # ---------- XP ----------

    async def award_xp(self, admin_id: int, user_id: int, amount: int) -> dict:
        self._guard(admin_id)
        if amount == 0 or abs(amount) > 100_000:
            return {"error": "Некорректная сумма XP (1–100000, можно отрицательную)"}
        async with self._uow:
            user = await self._uow.users.get_by_telegram_id(user_id)
            if user is None:
                return {"error": "Пользователь не найден"}
        result = await UserService(self._uow).award_xp(user_id, amount)
        if result is None:
            return {"error": "Не удалось начислить XP"}
        await self._audit(admin_id, "award_xp", user_id, f"amount={amount}; total={result.total_xp}")
        logger.info("ADMIN: %d начислил %d XP пользователю %d", admin_id, amount, user_id)
        return {"user_id": user_id, "amount": amount, "total_xp": result.total_xp}

    # ---------- рассылка ----------

    async def get_broadcast_audience(self, audience: str) -> list[int]:
        """Список получателей: 'all' (незабаненные) или 'premium' (активные)."""
        if audience == "premium":
            return await self._uow.users.get_premium_user_ids()
        return await self._uow.users.get_active_user_ids()

    async def broadcast(self, bot: Bot, admin_id: int, text: str, audience: str = "all") -> dict:
        """Рассылка с обязательным троттлингом и обработкой flood-лимита.

        Запускается фоновой задачей из хендлера, чтобы не блокировать апдейты.
        Текст отправляется как HTML (админ может использовать разметку).
        """
        self._guard(admin_id)
        if audience not in ("all", "premium"):
            return {"error": "Неизвестная аудитория (all/premium)"}
        user_ids = await self.get_broadcast_audience(audience)

        sent, failed = 0, 0
        for uid in user_ids:
            try:
                await bot.send_message(uid, text, parse_mode="HTML")
                sent += 1
            except TelegramRetryAfter as exc:
                # Flood-лимит: ждём указанное время и повторяем один раз.
                await asyncio.sleep(exc.retry_after + 1)
                try:
                    await bot.send_message(uid, text, parse_mode="HTML")
                    sent += 1
                except Exception:
                    failed += 1
            except Exception as e:
                failed += 1
                logger.warning("ADMIN broadcast: не доставлено %d: %s", uid, e)
            await asyncio.sleep(BROADCAST_DELAY_SECONDS)

        await self._audit(
            admin_id, "broadcast", None,
            f"audience={audience}; total={len(user_ids)}; sent={sent}; failed={failed}",
        )
        logger.info("ADMIN: рассылка (%s) завершена: %d/%d, ошибок %d", audience, sent, len(user_ids), failed)
        return {"audience": audience, "total": len(user_ids), "sent": sent, "failed": failed}