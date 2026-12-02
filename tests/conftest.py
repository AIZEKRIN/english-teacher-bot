"""Общие фикстуры для всех тестов: SQLite in-memory + сервисы."""
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from src.infrastructure.db.base import Base
# Регистрируем все ORM-модели в Base.metadata (важно для create_all!)
import src.infrastructure.db.models  # noqa: F401

from src.application.unit_of_work import UnitOfWork
from src.application.services.user_service import UserService
from src.application.services.duel_service import DuelService
from src.application.services.tournament_service import TournamentService
from src.application.services.vocabulary_service import VocabularyService


@pytest_asyncio.fixture
async def engine():
    """Свежий in-memory SQLite на каждый тест. StaticPool — одна БД на все connections."""
    eng = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    await eng.dispose()


@pytest_asyncio.fixture
async def session_factory(engine):
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest_asyncio.fixture
async def session(session_factory) -> AsyncSession:
    async with session_factory() as s:
        yield s


@pytest_asyncio.fixture
async def uow(session) -> UnitOfWork:
    return UnitOfWork(session)


# ─── Готовые сервисы ───
@pytest_asyncio.fixture
async def user_service(uow) -> UserService:
    return UserService(uow)


@pytest_asyncio.fixture
async def duel_service(uow) -> DuelService:
    return DuelService(uow)


@pytest_asyncio.fixture
async def tournament_service(uow) -> TournamentService:
    return TournamentService(uow)


@pytest_asyncio.fixture
async def vocabulary_service(uow) -> VocabularyService:
    return VocabularyService(uow)