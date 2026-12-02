"""Фильтры доступа для presentation-слоя."""
from __future__ import annotations

from aiogram.filters import BaseFilter
from aiogram.types import TelegramObject

from src.infrastructure.config.settings import Settings


class IsAdmin(BaseFilter):
    """Строгая проверка: событие допустимо только для администраторов.

    Вешается на весь админ-роутер (router.message.filter / router.callback_query.filter),
    поэтому обычные пользователи не могут вызвать ни команды, ни callback-кнопки,
    ни FSM-состояния админки. Settings инжектится через dishka (event context).
    """

    async def __call__(self, event: TelegramObject, settings: Settings) -> bool:
        user = getattr(event, "from_user", None)
        return user is not None and user.id in settings.admin_ids