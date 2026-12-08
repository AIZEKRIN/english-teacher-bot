"""Хендлер-тесты дуэлей: ответы, антидубль и финиш с начислением XP.

Хендлеры вызываются напрямую (без Dispatcher/сети): фейковые CallbackQuery/
Message/FSMContext + реальные сервисы на файловой SQLite (сессии хендлера
открываются из того же session_factory, поэтому нужен файл, а не :memory:).
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import src.infrastructure.db.models  # noqa: F401  (регистрация ORM-моделей)
from src.application.services.duel_service import DuelService
from src.application.services.user_service import UserService
from src.application.unit_of_work import UnitOfWork
from src.infrastructure.db.base import Base
from src.presentation.handlers import duels as di_duels

pytestmark = pytest.mark.asyncio

P1, P2 = 100, 200

QUESTIONS = [
    {"question": "Q1", "options": ["a", "b", "c", "d"], "correct": 0, "explanation": "e1"},
    {"question": "Q2", "options": ["a", "b", "c", "d"], "correct": 1, "explanation": "e2"},
    {"question": "Q3", "options": ["a", "b", "c", "d"], "correct": 2, "explanation": "e3"},
]


@pytest_asyncio.fixture
async def duel_env(tmp_path):
    """Файловая SQLite + session_factory: хендлер открывает из неё свои сессии."""
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'duel.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    yield factory
    await engine.dispose()


async def _make_active_duel(uow, svc, p1=P1, p2=P2) -> int:
    """Создаёт дуэль через сервис и активирует её (оба игрока в БД)."""
    with patch.object(uow.duels, "get_random_tests", return_value=QUESTIONS):
        created = await svc.create_duel(p1)
    duel_id = created["duel_id"]
    async with uow:
        duel = await uow.duels.get_by_id(duel_id)
        duel.player2_id = p2
        duel.status = "active"
    return duel_id


def _callback(data: str, user_id: int) -> MagicMock:
    cb = MagicMock()
    cb.data = data
    cb.from_user = SimpleNamespace(id=user_id)
    cb.answer = AsyncMock()
    cb.bot = MagicMock()
    cb.bot.send_message = AsyncMock()
    cb.message = MagicMock()
    cb.message.answer = AsyncMock()
    cb.message.edit_text = AsyncMock()
    return cb


def _message(user_id: int) -> MagicMock:
    msg = MagicMock()
    msg.from_user = SimpleNamespace(id=user_id)
    msg.answer = AsyncMock()
    msg.bot = MagicMock()
    msg.bot.send_message = AsyncMock()
    return msg


def _fsm() -> FSMContext:
    key = StorageKey(bot_id=1, chat_id=P1, user_id=P1)
    return FSMContext(storage=MemoryStorage(), key=key)


async def _xp(factory, user_id: int) -> int:
    """XP из свежей сессии — не из identity map тестового UoW."""
    async with factory() as session:
        return (await UnitOfWork(session).users.get_by_telegram_id(user_id)).xp


async def test_process_answer_shows_verdict_and_waits_for_opponent(duel_env):
    """Верный ответ: показываем вердикт и ждём соперника, без таймера."""
    async with duel_env() as session:
        uow = UnitOfWork(session)
        svc, users = DuelService(uow), UserService(uow)
        await users.register(P1, "p1", "P1")
        await users.register(P2, "p2", "P2")
        duel_id = await _make_active_duel(uow, svc)

        cb = _callback(f"dans:{duel_id}:0:0", P1)  # Q1, верный = 0
        await di_duels.process_answer(cb, _fsm(), svc, users, duel_env)

        assert cb.answer.await_count == 1
        assert cb.message.edit_text.await_count == 1
        assert "Верно" in cb.message.edit_text.await_args.args[0]
        assert any("Ждём соперника" in c.args[0] for c in cb.message.answer.await_args_list)


async def test_process_answer_out_of_order_shows_alert(duel_env):
    """Ответ не на текущий вопрос → алерт, вердикт не показываем."""
    async with duel_env() as session:
        uow = UnitOfWork(session)
        svc, users = DuelService(uow), UserService(uow)
        await users.register(P1, "p1", "P1")
        await users.register(P2, "p2", "P2")
        duel_id = await _make_active_duel(uow, svc)

        cb = _callback(f"dans:{duel_id}:1:0", P1)  # ждут вопрос 0, а пришёл 1
        await di_duels.process_answer(cb, _fsm(), svc, users, duel_env)

        assert cb.answer.await_args.kwargs.get("show_alert") is True
        cb.message.edit_text.assert_not_awaited()


async def test_process_answer_finishes_duel_and_awards_xp(duel_env, monkeypatch):
    """Оба прошли все вопросы → финиш, state.clear() и XP победителю/проигравшему."""
    monkeypatch.setattr(di_duels, "_send_question", AsyncMock())  # не плодим таймеры

    async with duel_env() as session:
        uow = UnitOfWork(session)
        svc, users = DuelService(uow), UserService(uow)
        await users.register(P1, "p1", "P1")
        await users.register(P2, "p2", "P2")
        duel_id = await _make_active_duel(uow, svc)
        state = _fsm()

        last_cb = None
        for q in range(len(QUESTIONS)):
            correct = QUESTIONS[q]["correct"]
            await di_duels.process_answer(
                _callback(f"dans:{duel_id}:{q}:{correct}", P1), state, svc, users, duel_env
            )
            wrong = (correct + 1) % len(QUESTIONS[q]["options"])
            last_cb = _callback(f"dans:{duel_id}:{q}:{wrong}", P2)
            await di_duels.process_answer(last_cb, state, svc, users, duel_env)

    assert await state.get_state() is None  # финиш очистил FSM
    assert await _xp(duel_env, P1) == 50  # победитель
    assert await _xp(duel_env, P2) == 10  # проигравший
    assert last_cb.bot.send_message.await_count >= 2  # итоги обоим


async def test_forfeit_duel_awards_opponent(duel_env):
    """Сдача: сопернику победа и +50 XP, игроку — сообщение о сдаче."""
    async with duel_env() as session:
        uow = UnitOfWork(session)
        svc, users = DuelService(uow), UserService(uow)
        await users.register(P1, "p1", "P1")
        await users.register(P2, "p2", "P2")
        duel_id = await _make_active_duel(uow, svc)
        state = _fsm()
        await state.update_data(duel_id=duel_id)

        msg = _message(P1)
        await di_duels.forfeit_duel(msg, state, svc, users)

        assert any("сдался" in c.args[0] for c in msg.answer.await_args_list)
        msg.bot.send_message.assert_awaited()  # уведомление победителю

    assert await _xp(duel_env, P2) == 50
