"""Тесты словаря (дополнение): меню, «Мои слова», повторение без слов, отмена/назад.

Дополняет test_vocabulary_handlers.py (добавление слова + оценка качества).
"""
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from src.application.services.adaptive_learning_service import AdaptiveLearningService
from src.application.services.vocabulary_service import VocabularyService
from src.infrastructure.db.models.vocabulary_orm import VocabularyWordORM
from src.presentation.handlers import vocabulary as vocab
from src.presentation.handlers.vocabulary import AddWordFSM, ReviewFSM

pytestmark = pytest.mark.asyncio

USER_ID = 100


def _message(user_id: int = USER_ID, text: str = "") -> MagicMock:
    msg = MagicMock()
    msg.from_user = MagicMock(id=user_id)
    msg.text = text
    msg.answer = AsyncMock()
    return msg


def _fsm(user_id: int = USER_ID) -> FSMContext:
    return FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=user_id, user_id=user_id))


async def _seed_due_word(uow, user_id: int = USER_ID, word: str = "cat") -> int:
    async with uow:
        obj = VocabularyWordORM(
            user_id=user_id, word=word, translation="кот", context=None,
            next_review=datetime.now() - timedelta(days=1),
        )
        uow._session.add(obj)
        await uow._session.flush()
        return obj.id


async def test_vocab_main_shows_menu():
    state = _fsm()
    await state.set_state(AddWordFSM.word)
    msg = _message()
    await vocab.vocab_main(msg, state)
    assert await state.get_state() is None
    assert "Словарь" in msg.answer.await_args.args[0]


async def test_my_words_empty(uow):
    msg = _message()
    await vocab.my_words(msg, VocabularyService(uow))
    assert "Словарь пуст" in msg.answer.await_args.args[0]


async def test_my_words_lists_words(uow):
    svc = VocabularyService(uow)
    await svc.add_word(USER_ID, "cat", "кот")
    msg = _message()
    await vocab.my_words(msg, svc)
    assert "cat" in msg.answer.await_args.args[0]


async def test_start_review_without_due(uow):
    msg = _message()
    await vocab.start_review(msg, _fsm(), VocabularyService(uow))
    assert "Все слова повторены" in msg.answer.await_args.args[0]


async def test_review_answer_finishes_when_no_more(uow, user_service):
    await user_service.register(USER_ID, "u", "U")
    word_id = await _seed_due_word(uow)
    state = _fsm()
    await state.set_state(ReviewFSM.reviewing)
    await state.update_data(word_id=word_id)
    msg = _message(text="5")

    await vocab.review_answer(msg, state, VocabularyService(uow), user_service, AdaptiveLearningService(uow))

    assert await state.get_state() is None  # больше слов нет → сброс
    assert any("Все слова повторены" in c.args[0] for c in msg.answer.await_args_list)


async def test_cancel_action_with_state():
    state = _fsm()
    await state.set_state(AddWordFSM.word)
    msg = _message()
    await vocab.cancel_action(msg, state)
    assert await state.get_state() is None
    assert "отменено" in msg.answer.await_args.args[0]


async def test_cancel_action_without_state():
    msg = _message()
    await vocab.cancel_action(msg, _fsm())
    assert "главное меню" in msg.answer.await_args.args[0]


async def test_back_to_main():
    state = _fsm()
    await state.set_state(AddWordFSM.word)
    msg = _message()
    await vocab.back_to_main(msg, state)
    assert await state.get_state() is None
    assert "Главное меню" in msg.answer.await_args.args[0]
