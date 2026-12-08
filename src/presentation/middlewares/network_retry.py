import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.exceptions import TelegramNetworkError
from aiogram.types import TelegramObject

logger = logging.getLogger(__name__)


class NetworkRetryMiddleware(BaseMiddleware):
    def __init__(self, max_retries: int = 3, base_delay: float = 1.0):
        self.max_retries = max_retries
        self.base_delay = base_delay
        super().__init__()

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        for attempt in range(self.max_retries + 1):
            try:
                return await handler(event, data)
            except TelegramNetworkError as exc:
                if attempt < self.max_retries:
                    wait = self.base_delay * (2 ** attempt)
                    logger.warning("Network error (attempt %d/%d), retrying in %.1fs | %s",
                                   attempt + 1, self.max_retries + 1, wait, exc)
                    await asyncio.sleep(wait)
                else:
                    logger.error("Network error exhausted all retries: %s", exc)
                    bot = data.get("bot")
                    chat_id = None
                    if hasattr(event, "message") and event.message:
                        chat_id = event.message.chat.id
                    elif hasattr(event, "callback_query") and event.callback_query and event.callback_query.message:
                        chat_id = event.callback_query.message.chat.id
                    if bot and chat_id:
                        try:
                            await bot.send_message(
                                chat_id=chat_id,
                                text="📡 <b>Проблемы со связью</b>\n\nНе удалось достучаться до Telegram.\nПроверь интернет и попробуй снова.",
                                parse_mode="HTML",
                            )
                        except Exception:
                            pass
                    return None
            except Exception:
                raise
