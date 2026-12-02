"""Быстрая диагностика локального запуска English Teacher Bot."""
import asyncio

import aiohttp

from src.infrastructure.config.settings import Settings
from src.infrastructure.db.session import create_engine, create_session_factory, init_db
from src.infrastructure.db.bootstrap import ensure_seed_content
from src.infrastructure.db.models import TestORM, LessonORM
from sqlalchemy import select, func


async def main() -> None:
    settings = Settings()
    print("=== English Teacher Bot doctor ===")
    print(f"DB: {settings.database_url}")
    print(f"Telegram proxy: {'ON' if settings.telegram_proxy else 'OFF'}")
    print(f"OpenAI key: {'SET' if settings.openai_api_key else 'NOT SET'}")
    print(f"OpenAI proxy: {settings.effective_openai_proxy or 'DIRECT'}")

    engine = create_engine(settings)
    await init_db(engine)
    stats = await ensure_seed_content(engine)
    print(f"DB content: lessons={stats['lessons']}, tests={stats['tests']}")

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(f"{settings.ollama_host}/api/tags", timeout=3) as r:
                print(f"Ollama: HTTP {r.status}")
    except Exception as exc:
        print(f"Ollama: OFF ({type(exc).__name__})")

    await engine.dispose()
    print("Doctor finished.")


if __name__ == "__main__":
    asyncio.run(main())
