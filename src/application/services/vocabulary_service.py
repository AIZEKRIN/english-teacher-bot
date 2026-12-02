from src.application.unit_of_work import UnitOfWork


class VocabularyService:
    def __init__(self, uow: UnitOfWork):
        self._uow = uow

    async def get_due_words(self, user_id: int, limit: int = 10):
        """Слова на повторение."""
        return await self._uow.vocabulary.get_due_words(user_id, limit)

    async def add_word(self, user_id: int, word: str, translation: str, context: str | None = None):
        """Добавить слово в словарь."""
        async with self._uow:
            return await self._uow.vocabulary.add_word(
                user_id, word, translation, context
            )

    async def review_word(self, word_id: int, quality: int):
        """Обновить интервал повторения по алгоритму SM-2."""
        async with self._uow:
            await self._uow.vocabulary.update_sm2(word_id, quality)
