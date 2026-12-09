"""Хендлер-тесты словаря: FSM добавления, повторение SM-2 и награды.

Хендлеры вызываются напрямую: фейковые Message/CallbackQuery/FSMContext +
реальные VocabularyService/UserService/AdaptiveLearningService на in-memory БД.
Новое слово по умолчанию не «к повторению» (next_review = +1 день), поэтому
для сценария повторения слово сидируется уже просроченным.
"""
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from src.application.services.adaptive_learning_service import AdaptiveLearningService
from src.application.services.vocabulary_service import VocabularyService
from src.application.unit_of_work import UnitOfWork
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
    key = StorageKey(bot_id=1, chat_id=user_id, user_id=user_id)
    return FSMContext(storage=MemoryStorage(), key=key)


async def _seed_due_word(uow, user_id: int = USER_ID, word: str = "cat") -> int:
    async with uow:
        obj = VocabularyWordORM(
            user_id=user_id, word=word, translation="кот", context=None,
            next_review=datetime.now() - timedelta(days=1),
        )
        uow._session.add(obj)
        await uow._session.flush()
        return obj.id


async def test_add_word_flow_awards_xp(uow, user_service, session_factory):
    await user_service.register(USER_ID, "u", "U")
    state = _fsm()
    vocab_service = VocabularyService(uow)

    await vocab.add_word_start(_message(), state)
    assert await state.get_state() == AddWordFSM.word.state
    await vocab.add_word_translation(_message(text="serendipity"), state)
    assert await state.get_state() == AddWordFSM.translation.state
    await vocab.add_word_context(_message(text="удача"), state)
    assert await state.get_state() == AddWordFSM.context.state

    finish = _message(text="What a serendipity!")
    await vocab.add_word_finish(finish, state, vocab_service, user_service)

    assert await state.get_state() is None
    assert await vocab_service.count_words(USER_ID) == 1
    async with session_factory() as session:
        fresh = UnitOfWork(session)
        assert (await fresh.users.get_by_telegram_id(USER_ID)).xp == 5


async def test_add_word_finish_skip_context_stores_none(uow, user_service):
    await user_service.register(USER_ID, "u", "U")
    state = _fsm()
    await state.set_state(AddWordFSM.context)
    await state.update_data(word="cat", translation="кот")
    vocab_service = VocabularyService(uow)

    await vocab.add_word_finish(_message(text="⏭ Пропустить"), state, vocab_service, user_service)

    words = await vocab_service.get_all_words(USER_ID)
    assert words and words[0].context is None


async def test_start_review_shows_due_word(uow):
    word_id = await _seed_due_word(uow)
    vocab_service = VocabularyService(uow)
    state = _fsm()
    msg = _message()
    await vocab.start_review(msg, state, vocab_service)
    assert await state.get_state() == ReviewFSM.reviewing.state
    assert (await state.get_data())["word_id"] == word_id


async def test_review_answer_high_quality_awards_more_xp(uow, user_service, session_factory):
    await user_service.register(USER_ID, "u", "U")
    word_id = await _seed_due_word(uow)
    vocab_service = VocabularyService(uow)
    state = _fsm()
    await state.set_state(ReviewFSM.reviewing)
    await state.update_data(word_id=word_id)

    msg = _message(text="5")
    await vocab.review_answer(msg, state, vocab_service, user_service, AdaptiveLearningService(uow))

    assert any("Отлично" in c.args[0] for c in msg.answer.await_args_list)
    async with session_factory() as session:
        fresh = UnitOfWork(session)
        assert (await fresh.users.get_by_telegram_id(USER_ID)).xp == 7  # quality>=4


async def test_review_answer_low_quality_awards_less(uow, user_service, session_factory):
    await user_service.register(USER_ID, "u", "U")
    word_id = await _seed_due_word(uow)
    vocab_service = VocabularyService(uow)
    state = _fsm()
    await state.set_state(ReviewFSM.reviewing)
    await state.update_data(word_id=word_id)

    msg = _message(text="1")
    await vocab.review_answer(msg, state, vocab_service, user_service, AdaptiveLearningService(uow))

    assert any("Нужно повторить" in c.args[0] for c in msg.answer.await_args_list)
    async with session_factory() as session:
        fresh = UnitOfWork(session)
        assert (await fresh.users.get_by_telegram_id(USER_ID)).xp == 3
