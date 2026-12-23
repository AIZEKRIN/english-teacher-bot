"""Тесты VocabularyService: add_word, review_word (SM-2), get_due_words."""
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from src.infrastructure.db.models.vocabulary_orm import VocabularyWordORM

pytestmark = pytest.mark.asyncio


async def test_add_word(vocabulary_service, uow):
    word = await vocabulary_service.add_word(
        user_id=100, word="hello", translation="привет", context="Hello, world!",
    )
    assert word.id is not None
    assert word.word == "hello"
    assert word.translation == "привет"
    # SM-2: начальные значения
    assert word.repetitions == 0
    assert word.interval == 1
    assert word.ease_factor == 2.5


async def test_review_word_correct_increases_interval(vocabulary_service, uow):
    word = await vocabulary_service.add_word(100, "cat", "кот")
    word_id = word.id

    # Качество 5 — «легко»
    await vocabulary_service.review_word(word_id, quality=5)

    # Достаём из БД
    result = await uow.vocabulary._session.execute(
        select(VocabularyWordORM).where(VocabularyWordORM.id == word_id)
    )
    w = result.scalar_one()
    assert w.repetitions == 1
    assert w.ease_factor >= 2.5  # растёт при quality=5
    assert w.next_review > datetime.now()


async def test_review_word_incorrect_resets(vocabulary_service, uow):
    word = await vocabulary_service.add_word(100, "dog", "собака")
    word_id = word.id

    # Сначала правильный ответ — увеличит интервал
    await vocabulary_service.review_word(word_id, quality=5)
    await vocabulary_service.review_word(word_id, quality=5)

    # Теперь неправильный (quality=1)
    await vocabulary_service.review_word(word_id, quality=1)

    result = await uow.vocabulary._session.execute(
        select(VocabularyWordORM).where(VocabularyWordORM.id == word_id)
    )
    w = result.scalar_one()
    # SM-2 сбрасывает прогресс
    assert w.repetitions == 0
    assert w.interval == 1
    # next_review = now + 1 день (SM-2 всегда откладывает на interval дней,
    # даже если quality низкий — просто interval сбрасывается в 1)
    now = datetime.now()
    assert now < w.next_review <= now + timedelta(days=1, minutes=1)


async def test_get_due_words_returns_added(vocabulary_service):
    # Свежее (ещё не повторённое) слово считается «пора повторить».
    await vocabulary_service.add_word(100, "alpha", "альфа")
    words = await vocabulary_service.get_due_words(100, limit=10)
    assert [w.word for w in words] == ["alpha"]
