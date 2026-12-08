import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Update

logger = logging.getLogger(__name__)


class LoggingMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        start = time.monotonic()

        # Правильно извлекаем пользователя из Update
        user = None
        if isinstance(event, Update):
            if event.message and event.message.from_user:
                user = event.message.from_user
            elif event.callback_query and event.callback_query.from_user:
                user = event.callback_query.from_user
        else:
            user = getattr(event, "from_user", None)

        user_info = f"{user.id} (@{user.username})" if user and user.username else f"{user.id}" if user else "unknown"

        try:
            result = await handler(event, data)
            duration = (time.monotonic() - start) * 1000
            logger.info("✅ %s | handled in %.1fms", user_info, duration)
            return result
        except Exception as exc:
            duration = (time.monotonic() - start) * 1000
            logger.error("❌ %s | failed after %.1fms | %s", user_info, duration, exc)
            raise
