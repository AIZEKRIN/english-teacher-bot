from src.application.unit_of_work import UnitOfWork


class LessonService:
    def __init__(self, uow: UnitOfWork):
        self._uow = uow

    async def get_all_lessons(self):
        """Все уроки по порядку."""
        return await self._uow.lessons.get_all()

    async def get_lesson(self, lesson_id: int):
        """Урок по ID."""
        return await self._uow.lessons.get_by_id(lesson_id)

    async def get_tests(self, lesson_id: int):
        """Тесты для урока."""
        return await self._uow.lessons.get_tests_by_lesson(lesson_id)

    async def complete_lesson(self, user_id: int, lesson_id: int, score: int) -> bool:
        """Сохраняет результат прохождения урока."""
        async with self._uow:
            lesson = await self._uow.lessons.get_by_id(lesson_id)
            if lesson is None:
                return False
            await self._uow.lessons.save_progress(user_id, lesson_id, score, completed=True)
            return True
