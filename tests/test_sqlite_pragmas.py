"""Проверка SQLite-настроек подключения (WAL и таймауты)."""
import pytest

from src.infrastructure.config.settings import Settings
from src.infrastructure.db.session import create_engine


@pytest.mark.asyncio
async def test_sqlite_pragmas_applied(tmp_path):
    settings = Settings(
        bot_token="test",
        _env_file=None,
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'pragma.db'}",
    )
    engine = create_engine(settings)
    try:
        async with engine.connect() as conn:
            journal_mode = (await conn.exec_driver_sql("PRAGMA journal_mode")).scalar()
            busy_timeout = (await conn.exec_driver_sql("PRAGMA busy_timeout")).scalar()
            foreign_keys = (await conn.exec_driver_sql("PRAGMA foreign_keys")).scalar()
    finally:
        await engine.dispose()

    assert str(journal_mode).lower() == "wal"
    assert busy_timeout == 5000
    assert foreign_keys == 1
