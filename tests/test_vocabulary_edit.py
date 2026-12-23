"""Тесты редактирования слов в словаре: меню, карточка, смена полей, удаление.

Хендлеры вызываются напрямую: фейковые Message/CallbackQuery/FSMContext +
реальный VocabularyService на in-memory БД.
"""
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from src.application.services.vocabulary_service import VocabularyService
from src.infrastructure.db.models.vocabulary_orm import VocabularyWordORM
from src.presentation.handlers import vocabulary as vocab
from src.presentation.handlers.vocabulary import EditWordFSM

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
    cb.message.edit_text = AsyncMock()
    return cb


def _fsm(user_id: int = USER_ID) -> FSMContext:
    return FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=user_id, user_id=user_id))


async def _seed_word(uow, user_id: int = USER_ID, word="cat", translation="кот", context=None) -> int:
    async with uow:
        obj = VocabularyWordORM(
            user_id=user_id, word=word, translation=translation, context=context,
            next_review=datetime.now(),
        )
        uow._session.add(obj)
        await uow._session.flush()
        return obj.id


async def test_edit_list_shows_words(uow):
    await _seed_word(uow, word="cat", translation="кот")
    msg = _message()
    await vocab.edit_words_start(msg, _fsm(), VocabularyService(uow))
    kb = msg.answer.await_args.kwargs["reply_markup"]
    labels = [b.text for row in kb.inline_keyboard for b in row]
    assert any("cat" in label for label in labels)


async def test_edit_list_empty(uow):
    msg = _message()
    await vocab.edit_words_start(msg, _fsm(), VocabularyService(uow))
    assert "Словарь пуст" in msg.answer.await_args.args[0]


async def test_open_word_editor_shows_card(uow):
    wid = await _seed_word(uow, word="cat", translation="кот")
    cb = _callback(f"vocab:edit:{wid}")
    await vocab.open_word_editor(cb, VocabularyService(uow))
    assert "cat" in cb.message.edit_text.await_args.args[0]
    cb.answer.assert_awaited()


async def test_update_translation_field(uow):
    wid = await _seed_word(uow, translation="")  # перевод не заполнен
    svc = VocabularyService(uow)
    state = _fsm()

    cb = _callback(f"vocab:edf:translation:{wid}")
    await vocab.choose_field_to_edit(cb, state, svc)
    assert await state.get_state() == EditWordFSM.editing.state
    assert (await state.get_data())["field"] == "translation"

    await vocab.save_edited_field(_message(text="кот"), state, svc)
    assert await state.get_state() is None
    word = await svc.get_word(wid, USER_ID)
    assert word.translation == "кот"


async def test_update_word_field(uow):
    wid = await _seed_word(uow, word="cta")
    svc = VocabularyService(uow)
    state = _fsm()
    await state.set_state(EditWordFSM.editing)
    await state.update_data(word_id=wid, field="word")
    await vocab.save_edited_field(_message(text="cat"), state, svc)
    assert (await svc.get_word(wid, USER_ID)).word == "cat"


async def test_clear_context_on_skip(uow):
    wid = await _seed_word(uow, context="a cat sat")
    svc = VocabularyService(uow)
    state = _fsm()
    await state.set_state(EditWordFSM.editing)
    await state.update_data(word_id=wid, field="context")
    await vocab.save_edited_field(_message(text="⏭ Пропустить"), state, svc)
    assert (await svc.get_word(wid, USER_ID)).context is None


async def test_delete_word_flow(uow):
    wid = await _seed_word(uow, word="cat")
    svc = VocabularyService(uow)
    cb = _callback(f"vocab:delyes:{wid}")
    await vocab.do_delete_word(cb, svc)
    assert await svc.count_words(USER_ID) == 0
    cb.answer.assert_awaited()


async def test_another_user_cannot_touch_word(uow):
    wid = await _seed_word(uow, user_id=USER_ID)
    svc = VocabularyService(uow)
    assert await svc.get_word(wid, 999) is None
    assert await svc.update_word(wid, 999, translation="x") is None
    assert await svc.delete_word(wid, 999) is False


# ─── Поиск и пагинация ───

async def test_search_words_finds_by_word_and_translation(uow):
    svc = VocabularyService(uow)
    await _seed_word(uow, word="cat", translation="кот")
    await _seed_word(uow, word="dog", translation="собака")
    assert [w.word for w in await svc.search_words(USER_ID, "cat")] == ["cat"]
    assert [w.word for w in await svc.search_words(USER_ID, "собак")] == ["dog"]


async def test_my_words_paginates_with_edit_buttons(uow):
    svc = VocabularyService(uow)
    for i in range(12):
        await _seed_word(uow, word=f"w{i:02d}", translation="x")
    msg = _message()
    await vocab.my_words(msg, svc)
    kb = msg.answer.await_args.kwargs["reply_markup"]
    callbacks = [b.callback_data for row in kb.inline_keyboard for b in row]
    assert any(c.startswith("vocab:edit:") for c in callbacks)
    assert "vocab:list:1" in callbacks  # 12 слов → 2 страницы


async def test_search_do_shows_results(uow):
    await _seed_word(uow, word="cat", translation="кот")
    state = _fsm()
    msg = _message(text="cat")
    await vocab.search_do(msg, state, VocabularyService(uow))
    assert "Найдено" in msg.answer.await_args.args[0]
    assert await state.get_state() is None


async def test_search_do_no_results(uow):
    state = _fsm()
    msg = _message(text="zzz")
    await vocab.search_do(msg, state, VocabularyService(uow))
    assert "Ничего не найдено" in msg.answer.await_args.args[0]
