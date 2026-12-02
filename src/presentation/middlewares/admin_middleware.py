from typing import Any, Awaitable, Callable, Dict
from aiogram import BaseMiddleware
from aiogram.types import Message, CallbackQuery, TelegramObject


class AdminMiddleware(BaseMiddleware):
    """Проверяет, что пользователь в списке админов."""

    def __init__(self, admin_ids: list[int]):
        self.admin_ids = set(admin_ids)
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

        if user_id is None or user_id not in self.admin_ids:
            if isinstance(event, Message):
                await event.answer(
                    "⛔ <b>Нет доступа.</b>\n\nТолько для администраторов.",
                    parse_mode="HTML",
                )
            elif isinstance(event, CallbackQuery):
                await event.answer("⛔ Нет доступа.", show_alert=True)
            return None

        return await handler(event, data)
