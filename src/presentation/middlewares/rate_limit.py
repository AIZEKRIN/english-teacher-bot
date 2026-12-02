import time
import logging
from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware
from aiogram.types import Message, CallbackQuery, TelegramObject

logger = logging.getLogger(__name__)


class RateLimitMiddleware(BaseMiddleware):
    """Sliding Window rate limiter. Админы без лимитов."""

    def __init__(
        self,
        limit_per_minute: int = 30,
        admin_ids: list[int] | None = None,
    ):
        self.limit_per_minute = limit_per_minute
        self.admin_ids = set(admin_ids or [])
        self._memory: dict[int, list[float]] = {}
        super().__init__()

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        user_id = None
        if isinstance(event, Message):
            user_id = event.from_user.id if event.from_user else None
        elif isinstance(event, CallbackQuery):
            user_id = event.from_user.id if event.from_user else None

        # Пропускаем: нет user_id или это админ
        if user_id is None or user_id in self.admin_ids:
            return await handler(event, data)

        now = time.monotonic()
        window = 60.0

        history = self._memory.get(user_id, [])
        # Очищаем старые записи
        history = [ts for ts in history if now - ts < window]

        if len(history) >= self.limit_per_minute:
            logger.warning("Rate limit: user %s | %d reqs/min", user_id, len(history))
            if isinstance(event, Message):
                await event.answer(
                    "⏳ <b>Слишком много запросов!</b>\n\n"
                    "Подожди немного и попробуй снова.",
                    parse_mode="HTML",
                )
            elif isinstance(event, CallbackQuery):
                await event.answer("⏳ Слишком много запросов!", show_alert=True)
            return None

        history.append(now)
        if history:
            self._memory[user_id] = history
        else:
            self._memory.pop(user_id, None)
        # Cheap bounded cleanup: stale users disappear as traffic arrives.
        if len(self._memory) > 10000:
            stale = [uid for uid, stamps in self._memory.items() if not stamps or now - stamps[-1] >= window]
            for uid in stale[: max(1, len(stale) // 2)]:
                self._memory.pop(uid, None)
        return await handler(event, data)
