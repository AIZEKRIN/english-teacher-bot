"""Глобальный перехват ошибок с полным логированием traceback + алерты админам."""
import logging
from collections.abc import Awaitable, Callable
from html import escape
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from src.infrastructure.alerts import notify_admins

logger = logging.getLogger(__name__)


class GlobalErrorMiddleware(BaseMiddleware):
    """Ловит необработанные исключения: пишет traceback в лог,
    пользователю отправляет вежливое сообщение, админам — алерт (троттлинг 10 мин)."""

    def __init__(self, admin_ids: list[int] | None = None) -> None:
        self._admin_ids = admin_ids or []

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        try:
            return await handler(event, data)
        except Exception as exc:
            # Полный traceback в консоль — теперь ошибки не прячутся
            logger.exception("❌ Необработанная ошибка при обработке события")

            # Алерт владельцу (не блокирует обработку, троттлинг внутри).
            if self._admin_ids:
                bot = data.get("bot")
                if bot is not None:
                    user = getattr(event, "from_user", None)
                    uid = user.id if user else "?"
                    await notify_admins(
                        bot, self._admin_ids, "handler_error",
                        f"Ошибка хендлера (user <code>{uid}</code>):\n"
                        f"<code>{escape(type(exc).__name__)}: {escape(str(exc)[:300])}</code>",
                    )

            if isinstance(event, Message):
                try:
                    await event.answer(
                        "⚠️ Произошла ошибка. Мы уже работаем над ней."
                    )
                except Exception:
                    pass
            elif isinstance(event, CallbackQuery):
                try:
                    await event.answer(
                        "⚠️ Ошибка. Попробуй ещё раз.",
                        show_alert=True,
                    )
                except Exception:
                    pass
            # Глотаем исключение, чтобы бот продолжал работать
            return None
