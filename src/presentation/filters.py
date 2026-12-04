"""Фильтры доступа для presentation-слоя."""

from __future__ import annotations

from typing import Any

from aiogram.filters import BaseFilter
from aiogram.types import TelegramObject
from dishka.integrations.aiogram import CONTAINER_NAME

from src.infrastructure.config.settings import Settings


class IsAdmin(BaseFilter):
    """Строгая проверка: событие допустимо только для администраторов.

    Вешается на весь админ-роутер (router.message.filter / router.callback_query.filter).

    ВАЖНО: root-фильтры роутера aiogram проверяет ДО инъекции dishka в хендлеры,
    поэтому Settings нельзя объявлять параметром — его здесь не будет, и фильтр
    упадёт с TypeError, обрывая обработку ВСЕХ апдейтов (бот станет «глухим»).
    Вместо этого берём request-контейнер из kwargs (его кладёт ContainerMiddleware
    на уровне Dispatcher) и достаём Settings сами.
    """

    async def __call__(self, event: TelegramObject, **kwargs: Any) -> bool:
        container = kwargs.get(CONTAINER_NAME)
        if container is None:
            # Нет DI-контекста — безопасный отказ (fail closed).
            return False
        settings = await container.get(Settings)
        user = getattr(event, "from_user", None)
        return user is not None and user.id in settings.admin_ids
