from abc import ABC, abstractmethod
from typing import Any


class IUserRepository(ABC):
    @abstractmethod
    async def get_by_telegram_id(self, user_id: int) -> Any: ...

    @abstractmethod
    async def get_or_create(self, user_id: int, username: str | None, full_name: str | None) -> Any: ...

    @abstractmethod
    async def add_xp(self, user_id: int, amount: int) -> None: ...

    @abstractmethod
    async def update_streak(self, user_id: int) -> None: ...

    @abstractmethod
    async def get_leaderboard(self, limit: int = 10) -> list[Any]: ...


class ILessonRepository(ABC):
    @abstractmethod
    async def get_all(self) -> list[Any]: ...

    @abstractmethod
    async def get_by_id(self, lesson_id: int) -> Any | None: ...

    @abstractmethod
    async def get_tests_by_lesson(self, lesson_id: int) -> list[Any]: ...


class IVocabularyRepository(ABC):
    @abstractmethod
    async def get_due_words(self, user_id: int, limit: int = 10) -> list[Any]: ...

    @abstractmethod
    async def add_word(self, user_id: int, word: str, translation: str, context: str | None = None) -> Any: ...

    @abstractmethod
    async def update_sm2(self, word_id: int, quality: int) -> None: ...

    @abstractmethod
    async def get_word(self, word_id: int, user_id: int) -> Any | None: ...

    @abstractmethod
    async def update_word(self, word_id: int, user_id: int, **fields: Any) -> Any | None: ...

    @abstractmethod
    async def delete_word(self, word_id: int, user_id: int) -> bool: ...
