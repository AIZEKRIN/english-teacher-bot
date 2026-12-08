from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import Message, TelegramObject
from sqlalchemy.ext.asyncio import async_sessionmaker

from src.application.services.user_service import UserService
from src.application.unit_of_work import UnitOfWork
from src.infrastructure.db.repositories.user_repository import UserRepository


class RegistrationMiddleware(BaseMiddleware):
    def __init__(self, session_factory: async_sessionmaker):
        self.session_factory = session_factory
        super().__init__()

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if isinstance(event, Message) and event.from_user:
            async with self.session_factory() as session:
                repo = UserRepository(session)
                await repo.get_or_create(
                    user_id=event.from_user.id,
                    username=event.from_user.username,
                    full_name=event.from_user.full_name,
                )
                await session.commit()
                # Стрик обновляется при ЛЮБОМ сообщении пользователя.
                # touch() идемпотентен в рамках одного календарного дня
                # (diff_days == 0 → без изменений), двойного начисления нет.
                await UserService(UnitOfWork(session)).touch(event.from_user.id)
        return await handler(event, data)
