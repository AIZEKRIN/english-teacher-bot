"""Хендлер-тесты песен: угадывание, нечёткое совпадение, попытки и сдача.

Хендлеры вызываются напрямую: фейковые Message/CallbackQuery/FSMContext +
реальные UserService/antifarm на in-memory БД.
"""
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from src.application.unit_of_work import UnitOfWork
from src.presentation.handlers import songs
from src.presentation.handlers.songs import SONGS, SongsFSM

pytestmark = pytest.mark.asyncio

USER_ID = 100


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


async def _enter(state: FSMContext, song_idx: int, attempts: int = 0) -> None:
    await state.set_state(SongsFSM.guessing)
    await state.update_data(song_idx=song_idx, attempts=attempts)


async def test_start_song_sets_state():
    cb = _callback("song:0")
    state = _fsm()
    await songs.start_song(cb, state)
    assert await state.get_state() == SongsFSM.guessing.state
    assert (await state.get_data())["song_idx"] == 0
    cb.message.answer.assert_awaited()


async def test_guess_correct_first_try_awards_xp(uow, user_service, session_factory):
    await user_service.register(USER_ID, "u", "U")
    state = _fsm()
    await _enter(state, 0)
    msg = _message(text=SONGS[0]["answer"])  # "shape"

    await songs.guess_word(msg, state, user_service)

    assert await state.get_state() is None
    assert any("первой попытки" in c.args[0] for c in msg.answer.await_args_list)
    async with session_factory() as session:
        fresh = UnitOfWork(session)
        assert (await fresh.users.get_by_telegram_id(USER_ID)).xp == 15


async def test_guess_fuzzy_typo_accepted(uow, user_service):
    state = _fsm()
    await _enter(state, 0)
    msg = _message(text="shap")  # нечёткое совпадение с "shape"
    await songs.guess_word(msg, state, user_service)
    assert await state.get_state() is None


async def test_wrong_first_attempt_gives_letter_hint(uow, user_service):
    state = _fsm()
    await _enter(state, 0)
    msg = _message(text="zzz")
    await songs.guess_word(msg, state, user_service)
    assert (await state.get_data())["attempts"] == 1
    assert any("начинается на" in c.args[0] for c in msg.answer.await_args_list)


async def test_third_wrong_attempt_ends_game(uow, user_service):
    state = _fsm()
    await _enter(state, 0, attempts=2)
    msg = _message(text="zzz")
    await songs.guess_word(msg, state, user_service)
    assert await state.get_state() is None
    assert any("Попытки кончились" in c.args[0] for c in msg.answer.await_args_list)


async def test_give_up_reveals_answer():
    cb = _callback("songgiveup")
    state = _fsm()
    await _enter(state, 1)
    await songs.song_give_up(cb, state)
    assert await state.get_state() is None
    assert SONGS[1]["answer"] in cb.message.answer.await_args.args[0]


async def test_song_hint():
    cb = _callback("songhint:2")
    await songs.song_hint(cb)
    assert SONGS[2]["hint"] in cb.message.answer.await_args.args[0]
    cb.answer.assert_awaited()
