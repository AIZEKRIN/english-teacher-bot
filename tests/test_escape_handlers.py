"""Хендлер-тесты Escape Room: прогресс, опечатки, финиш с XP и выход.

Хендлеры вызываются напрямую: фейковые Message/CallbackQuery/FSMContext +
реальные UserService/antifarm на in-memory БД. Игра засчитывает ответы по
точному совпадению или нечёткой похожести (difflib) и не даёт XP дважды.
"""
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from src.application.unit_of_work import UnitOfWork
from src.presentation.handlers import escape
from src.presentation.handlers.escape import ESCAPE_ROOM, EscapeFSM

pytestmark = pytest.mark.asyncio

USER_ID = 100
PUZZLES = ESCAPE_ROOM["puzzles"]


def _message(user_id: int = USER_ID, text: str = "") -> MagicMock:
    msg = MagicMock()
    msg.from_user = MagicMock(id=user_id)
    msg.text = text
    msg.answer = AsyncMock()
    return msg


def _callback(data: str, user_id: int = USER_ID) -> MagicMock:
    cb = MagicMock()
    cb.data = data
    cb.from_user = MagicMock(id=user_id)
    cb.answer = AsyncMock()
    cb.message = MagicMock()
    cb.message.answer = AsyncMock()
    return cb


def _fsm(user_id: int = USER_ID) -> FSMContext:
    key = StorageKey(bot_id=1, chat_id=user_id, user_id=user_id)
    return FSMContext(storage=MemoryStorage(), key=key)


async def _enter(state: FSMContext, puzzle: int) -> None:
    await state.set_state(EscapeFSM.in_escape)
    await state.update_data(puzzle=puzzle)


async def test_start_escape_sets_state_and_shows_first_puzzle():
    cb = _callback("escape:start")
    state = _fsm()
    await escape.start_escape(cb, state)
    assert await state.get_state() == EscapeFSM.in_escape.state
    assert (await state.get_data())["puzzle"] == 0
    cb.message.answer.assert_awaited()


async def test_answer_exact_advances(uow, user_service):
    state = _fsm()
    await _enter(state, 0)
    msg = _message(text=PUZZLES[0]["answer"])
    await escape.answer(msg, state, user_service)
    assert (await state.get_data())["puzzle"] == 1
    assert any("Верно" in c.args[0] for c in msg.answer.await_args_list)


async def test_answer_fuzzy_typo_accepted(uow, user_service):
    state = _fsm()
    await _enter(state, 0)
    msg = _message(text="shine")  # опечатка к "shines", ratio ~0.91
    await escape.answer(msg, state, user_service)
    assert (await state.get_data())["puzzle"] == 1


async def test_answer_wrong_keeps_state(uow, user_service):
    state = _fsm()
    await _enter(state, 0)
    msg = _message(text="zzzzz")
    await escape.answer(msg, state, user_service)
    assert (await state.get_data())["puzzle"] == 0
    assert any("не поддался" in c.args[0] for c in msg.answer.await_args_list)


async def test_final_puzzle_awards_xp_and_unlocks(uow, user_service, session_factory):
    await user_service.register(USER_ID, "u", "U")
    state = _fsm()
    await _enter(state, len(PUZZLES) - 1)
    msg = _message(text=PUZZLES[-1]["answer"])
    await escape.answer(msg, state, user_service)

    assert await state.get_state() is None  # победа → state.clear()
    assert any("ПОБЕГ УДАЛСЯ" in c.args[0] for c in msg.answer.await_args_list)
    async with session_factory() as session:
        fresh = UnitOfWork(session)
        assert (await fresh.users.get_by_telegram_id(USER_ID)).xp == 100


async def test_hint_shows_hint():
    cb = _callback("ehint:2")
    await escape.hint(cb)
    assert PUZZLES[2]["hint"] in cb.message.answer.await_args.args[0]
    cb.answer.assert_awaited()


async def test_give_up_clears_state():
    cb = _callback("egiveup")
    state = _fsm()
    await _enter(state, 3)
    await escape.give_up(cb, state)
    assert await state.get_state() is None
    cb.message.answer.assert_awaited()
