import asyncio

from sqlalchemy.ext.asyncio import create_async_engine

import src.infrastructure.db.models  # noqa: F401
from src.infrastructure.config.settings import Settings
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
