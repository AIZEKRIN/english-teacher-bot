"""Тест dev-страховки ensure_schema: недостающие колонки добавляются автоматически."""

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import StaticPool

from src.infrastructure.db.session import ensure_schema, init_db

pytestmark = pytest.mark.asyncio


async def _engine():
    eng = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    return eng


async def test_ensure_schema_adds_missing_columns():
    eng = await _engine()
    try:
        async with eng.begin() as conn:
            # Старая схема users: без is_banned/is_premium/premium_until.
            await conn.execute(
                text(
                    "CREATE TABLE users (id INTEGER PRIMARY KEY, user_id INTEGER UNIQUE, "
                    "username VARCHAR, full_name VARCHAR, xp INTEGER DEFAULT 0)"
                )
            )
        applied = await ensure_schema(eng)
        assert "users.is_banned" in applied
        assert "users.is_premium" in applied
        assert "users.premium_until" in applied
        # Повторный вызов — идемпотентен.
        assert await ensure_schema(eng) == []
        # Данные не тронуты, дефолты работают.
        async with eng.begin() as conn:
            await conn.execute(text("INSERT INTO users (user_id, username) VALUES (1, 'u')"))
            row = (
                await conn.execute(text("SELECT is_banned, is_premium FROM users WHERE user_id=1"))
            ).one()
            assert row == (0, 0)
    finally:
        await eng.dispose()


async def test_ensure_schema_noop_on_fresh_db():
    eng = await _engine()
    try:
        await init_db(eng)
        assert await ensure_schema(eng) == []
    finally:
        await eng.dispose()
