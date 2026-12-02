from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from src.infrastructure.config.settings import Settings
from src.infrastructure.db.base import Base
import src.infrastructure.db.models  # noqa: F401


def create_engine(settings: Settings) -> AsyncEngine:
    """Создаёт async engine с пулом соединений."""
    kwargs = {"pool_pre_ping": True, "echo": False}
    if settings.database_url.startswith("sqlite"):
        # SQLite does not support QueuePool sizing arguments.
        return create_async_engine(settings.database_url, **kwargs)
    return create_async_engine(
        settings.database_url,
        pool_size=20,
        max_overflow=10,
        **kwargs,
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Создаёт фабрику асинхронных сессий."""
    return async_sessionmaker(
        bind=engine,
        expire_on_commit=False,
        autoflush=False,
        autocommit=False,
    )


async def get_session(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncGenerator[AsyncSession, None]:
    """Async generator для DI — выдаёт сессию и закрывает её."""
    async with session_factory() as session:
        yield session


async def init_db(engine: AsyncEngine) -> None:
    """Создаёт все таблицы (только для dev-режима)."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
