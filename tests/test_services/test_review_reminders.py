"""Тесты напоминаний SM-2: агрегация по пользователям + плюрализация."""
from datetime import datetime, timedelta

import pytest

from src.infrastructure.db.models.vocabulary_orm import VocabularyWordORM
from src.infrastructure.scheduler.scheduler import _plural_words

pytestmark = pytest.mark.asyncio


async def test_due_counts_only_users_with_due_words(uow, session, vocabulary_service):
    # Свежее слово: next_review завтра — не попадает в напоминание.
    await vocabulary_service.add_word(user_id=1, word="fresh", translation="свежий")
    # Просроченные слова пользователя 2.
    for word in ("due1", "due2"):
        session.add(VocabularyWordORM(
            user_id=2, word=word, translation="перевод",
            next_review=datetime.now() - timedelta(days=1),
        ))
    await session.commit()

    counts = await uow.vocabulary.get_due_counts_by_user()
    assert counts == [(2, 2)]


async def test_due_counts_empty_when_nothing_due(uow, vocabulary_service):
    await vocabulary_service.add_word(user_id=1, word="fresh", translation="свежий")
    assert await uow.vocabulary.get_due_counts_by_user() == []


def test_plural_words():
    assert _plural_words(1) == "слово"
    assert _plural_words(2) == "слова"
    assert _plural_words(5) == "слов"
    assert _plural_words(11) == "слов"
    assert _plural_words(21) == "слово"
    assert _plural_words(112) == "слов"