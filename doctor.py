"""Быстрая диагностика English Teacher Bot.

Проверяет: БД (init + seed) и RouterAI (ключ + доступность каталога).
Ollama/Gemini/OpenAI больше не поддерживаются — единственный
AI-провайдер RouterAI (см. коммит 75b6d49).
"""
import asyncio

import aiohttp

from src.infrastructure.config.settings import Settings
from src.infrastructure.db.bootstrap import ensure_seed_content
from src.infrastructure.db.session import create_engine, ensure_schema, init_db


async def main() -> None:
    settings = Settings()
    print("=== English Teacher Bot doctor ===")
    print(f"DB: {settings.database_url}")
    print(f"Telegram proxy: {'ON' if settings.telegram_proxy else 'OFF (direct)'}")
    print(
        f"RouterAI: {'CONFIGURED' if settings.is_routerai_configured else 'NOT CONFIGURED'}"
        f" (base={settings.routerai_base_url}, model={settings.routerai_model})"
    )

    engine = create_engine(settings)
    await init_db(engine)
    # Как и в src/main.py: create_all не добавляет колонки в существующие
    # таблицы — ensure_schema дотягивает отставшую схему до ORM.
    schema_changes = await ensure_schema(engine)
    if schema_changes:
        print(f"Schema updated: {', '.join(schema_changes)}")
    stats = await ensure_seed_content(engine)
    print(f"DB content: lessons={stats['lessons']}, tests={stats['tests']}")

    # RouterAI: проверка доступности каталога (не требует ключа).
    if settings.routerai_base_url:
        try:
            async with aiohttp.ClientSession() as session:
                url = settings.routerai_base_url.rstrip("/") + "/models"
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=5)) as r:
                    print(f"RouterAI catalog: HTTP {r.status} ({url})")
        except Exception as exc:
            print(f"RouterAI catalog: OFF ({type(exc).__name__}: {exc})")

    # Health endpoint: подтверждает, что бот реально запущен и отвечает.
    health_url = f"http://127.0.0.1:{settings.health_port}/health"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(health_url, timeout=aiohttp.ClientTimeout(total=3)) as r:
                print(f"Health endpoint: HTTP {r.status} ({health_url})")
    except Exception as exc:
        print(f"Health endpoint: OFF ({type(exc).__name__}) — бот не запущен? ({health_url})")

    await engine.dispose()
    print("Doctor finished.")


if __name__ == "__main__":
    asyncio.run(main())
