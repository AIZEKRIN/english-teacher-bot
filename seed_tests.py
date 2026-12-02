"""Скрипт для наполнения базы тестовыми вопросами.

Нужен для: дуэлей и кнопки «Пройти тест» в уроках.
Запуск:  python seed_tests.py   (из папки C:\\english-bot-v2)
"""
import asyncio

from sqlalchemy import select

from src.infrastructure.config.settings import Settings
from src.infrastructure.db.session import create_engine, create_session_factory
from src.infrastructure.db.models.lesson_orm import LessonORM
from src.infrastructure.db.models.test_orm import TestORM


# (вопрос, [варианты], индекс верного ответа, объяснение)
DEMO_TESTS = [
    ("She ___ to school every day.", ["go", "goes", "going", "went"], 1,
     "Present Simple: с he/she/it глагол берёт окончание -s/-es"),
    ("I ___ my homework yesterday.", ["do", "does", "did", "done"], 2,
     "Past Simple: вспомогательный did для прошедшего времени"),
    ("They ___ here since 2015.", ["live", "lived", "have lived", "are living"], 2,
     "Present Perfect: since + точка в прошлом → have lived"),
    ("Look! The baby ___ .", ["sleeps", "is sleeping", "slept", "has slept"], 1,
     "Present Continuous: действие происходит прямо сейчас (Look!)"),
    ("If I ___ rich, I would travel the world.", ["am", "was", "were", "will be"], 2,
     "Второй тип условных: If I were... (субънктив)"),
    ("He ___ just ___ his lunch.", ["has / finished", "have / finished", "had / finished", "is / finishing"], 0,
     "Present Perfect с just: has + V3, he → has"),
    ("We ___ to Paris last summer.", ["go", "goes", "went", "have gone"], 2,
     "Past Simple для завершённого действия в прошлом (last summer)"),
    ("There ___ a lot of people at the party.", ["was", "were", "is", "are"], 1,
     "a lot of people — множественное число → were"),
    ("She is interested ___ music.", ["on", "in", "at", "for"], 1,
     "Устойчивое сочетание: to be interested in"),
    ("I have lived here ___ ten years.", ["since", "for", "from", "at"], 1,
     "for + период времени (ten years), since + точка"),
    ("He ___ play tennis when he was young.", ["can", "could", "must", "may"], 1,
     "Прошедшее время от can → could"),
    ("The letter ___ yesterday.", ["wrote", "was written", "is written", "has written"], 1,
     "Passive Voice: was/were + V3, yesterday → was written"),
    ("___ you ever ___ to London?", ["Did / be", "Have / been", "Had / been", "Do / be"], 1,
     "Present Perfect: Have you ever been...?"),
    ("She ___ TV when I came home.", ["watched", "was watching", "has watched", "watches"], 1,
     "Past Continuous: длительное действие, прерванное другим (when I came)"),
    ("I ___ my keys. I can't find them.", ["lost", "have lost", "had lost", "lose"], 1,
     "Present Perfect: результат важен сейчас (can't find them)"),
    ("This book is ___ than that one.", ["interesting", "more interesting", "most interesting", "interestinger"], 1,
     "Сравнительная степень длинного прилагательного: more + прилагательное"),
    ("___ she like coffee?", ["Do", "Does", "Is", "Has"], 1,
     "Present Simple, she → Does"),
    ("We ___ each other for a long time.", ["know", "knew", "have known", "are knowing"], 2,
     "Present Perfect: for a long time → have known"),
    ("He asked me where I ___ .", ["live", "lived", "am living", "will live"], 1,
     "Согласование времён: asked (прошлое) → lived"),
    ("You ___ smoke here. It's forbidden.", ["must", "mustn't", "can", "should"], 1,
     "Запрет: mustn't = категорический нельзя"),
]


async def main() -> None:
    settings = Settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    async with session_factory() as session:
        # Проверяем уроки
        result = await session.execute(select(LessonORM))
        lessons = result.scalars().all()
        if not lessons:
            print("❌ В базе нет уроков! Сначала запусти: python seed_lessons.py")
            return

        # Не дублируем: если тесты уже есть — выходим
        result = await session.execute(select(TestORM))
        existing = result.scalars().all()
        if existing:
            print(f"ℹ️ В базе уже {len(existing)} тестов — ничего не добавляю.")
            return

        # Раскидываем вопросы по урокам по кругу
        for i, (question, options, correct, explanation) in enumerate(DEMO_TESTS):
            lesson = lessons[i % len(lessons)]
            session.add(TestORM(
                lesson_id=lesson.id,
                question=question,
                options=options,
                correct=correct,
                explanation=explanation,
            ))

        await session.commit()
        print(f"✅ Добавлено {len(DEMO_TESTS)} тестов к {len(lessons)} уроку(ам)!")
        print("Теперь: дуэли и «Пройти тест» в уроках будут работать.")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
