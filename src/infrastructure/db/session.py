from collections.abc import AsyncGenerator

from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

import src.infrastructure.db.models  # noqa: F401
from src.infrastructure.config.settings import Settings
from src.infrastructure.db.base import Base


def create_engine(settings: Settings) -> AsyncEngine:
    """Создаёт async engine с пулом соединений."""
    kwargs = {"pool_pre_ping": True, "echo": False}
    if settings.database_url.startswith("sqlite"):
        # SQLite does not support QueuePool sizing arguments.
        engine = create_async_engine(settings.database_url, **kwargs)

        @event.listens_for(engine.sync_engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
            # WAL + busy_timeout: без них фоновый планировщик и хендлеры
            # периодически ловят «database is locked» на одном файле.
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute("PRAGMA journal_mode=WAL")
                cursor.execute("PRAGMA busy_timeout=5000")
                cursor.execute("PRAGMA foreign_keys=ON")
            finally:
                cursor.close()

        return engine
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


async def ensure_schema(engine: AsyncEngine) -> list[str]:
    """Dev-страховка: добавляет недостающие колонки в существующие таблицы.

    create_all создаёт новые таблицы, но НЕ обновляет старые — из-за этого
    бот падал на 'no such column' после этапов с новыми полями. Здесь
    сравниваем ORM-модели с реальной схемой и добавляем только отсутствующие
    nullable/default-колонки (безопасно, данные не трогаются). NOT NULL без
    default не добавляем автоматически — это требует осознанной миграции.

    Возвращает список применённых изменений (для лога).
    """
    from sqlalchemy import inspect, text

    def _collect_missing(sync_conn) -> list[tuple[str, str, object]]:
        inspector = inspect(sync_conn)
        existing_tables = set(inspector.get_table_names())
        missing: list[tuple[str, str, object]] = []
        for table in Base.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue  # новую таблицу создаст create_all
            existing_cols = {c["name"] for c in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name in existing_cols:
                    continue
                if column.nullable is False and column.server_default is None and column.default is None:
                    raise RuntimeError(
                        f"Схема БД устарела: {table.name}.{column.name} (NOT NULL без default). "
                        "Примени миграцию Alembic вручную."
                    )
                missing.append((table.name, column.name, column))
        return missing

    async with engine.begin() as conn:
        missing = await conn.run_sync(_collect_missing)
        applied: list[str] = []
        for table_name, column_name, column in missing:
            col_type = column.type.compile(dialect=engine.dialect)
            ddl = f'ALTER TABLE "{table_name}" ADD COLUMN "{column_name}" {col_type}'
            if column.server_default is not None:
                default_sql = str(column.server_default.arg)
                # SQLite не принимает функциональные дефолты вроде now() в ALTER.
                if engine.dialect.name == "sqlite" and "(" in default_sql:
                    default_sql = "CURRENT_TIMESTAMP"
                ddl += f" DEFAULT {default_sql}"
            elif column.default is not None and getattr(column.default, "is_scalar", False):
                value = column.default.arg
                rendered = "0" if value is False else "1" if value is True else repr(value)
                ddl += f" DEFAULT {rendered}"
            # NOT NULL в ALTER допустим только с константным дефолтом;
            # для сложных случаев добавляем nullable-колонку (безопасно для данных).
            if column.nullable is False and "DEFAULT" in ddl and "CURRENT_TIMESTAMP" not in ddl:
                ddl += " NOT NULL"
            await conn.execute(text(ddl))
            applied.append(f"{table_name}.{column_name}")
        return applied
