import asyncio

from sqlalchemy.ext.asyncio import create_async_engine

from src.infrastructure.config.settings import Settings

# ВАЖНО: импортируем все модели, чтобы они зарегистрировались в Base.metadata
from src.infrastructure.db import models as _models  # noqa: F401
from src.infrastructure.db.base import Base


async def init():
    settings = Settings()
    engine = create_async_engine(settings.database_url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("✅ База создана!")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(init())
