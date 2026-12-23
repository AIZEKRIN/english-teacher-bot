from src.application.unit_of_work import UnitOfWork


class VocabularyService:
    def __init__(self, uow: UnitOfWork):
        self._uow = uow

    async def get_due_words(self, user_id: int, limit: int = 10):
        """Слова на повторение."""
        return await self._uow.vocabulary.get_due_words(user_id, limit)

    async def get_all_words(self, user_id: int, limit: int = 50):
        """Все слова пользователя (раздел «Мои слова»)."""
        return await self._uow.vocabulary.get_user_words(user_id, limit)

    async def search_words(self, user_id: int, query: str, limit: int = 20):
        """Поиск слов/переводов по подстроке."""
        return await self._uow.vocabulary.search_words(user_id, query, limit)

    async def count_words(self, user_id: int) -> int:
        """Всего слов в словаре пользователя."""
        return await self._uow.vocabulary.count_words(user_id)

    async def count_due_words(self, user_id: int) -> int:
        """Сколько слов ждут повторения сейчас."""
        return await self._uow.vocabulary.count_due_words(user_id)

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

    async def get_word(self, word_id: int, user_id: int):
        """Слово по id (в рамках пользователя)."""
        return await self._uow.vocabulary.get_word(word_id, user_id)

    async def update_word(
        self,
        word_id: int,
        user_id: int,
        *,
        word: str | None = None,
        translation: str | None = None,
        set_context: bool = False,
        context: str | None = None,
    ):
        """Изменить слово/перевод/контекст."""
        async with self._uow:
            return await self._uow.vocabulary.update_word(
                word_id,
                user_id,
                word=word,
                translation=translation,
                set_context=set_context,
                context=context,
            )

    async def delete_word(self, word_id: int, user_id: int) -> bool:
        """Удалить слово из словаря."""
        async with self._uow:
            return await self._uow.vocabulary.delete_word(word_id, user_id)
