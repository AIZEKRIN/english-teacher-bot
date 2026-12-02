"""Глобальный перехват ошибок с полным логированием traceback."""
import logging
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Message, CallbackQuery

logger = logging.getLogger(__name__)


class GlobalErrorMiddleware(BaseMiddleware):
    """Ловит необработанные исключения: пишет traceback в лог,
    пользователю отправляет вежливое сообщение."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        try:
            return await handler(event, data)
        except Exception:
            # Полный traceback в консоль — теперь ошибки не прячутся
            logger.exception("❌ Необработанная ошибка при обработке события")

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