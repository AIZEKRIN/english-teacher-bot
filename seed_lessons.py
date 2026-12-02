import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker

from src.infrastructure.config.settings import Settings
from src.infrastructure.db.base import Base
from src.infrastructure.db.models import LessonORM


async def seed():
    settings = Settings()
    engine = create_async_engine(settings.database_url)
    async_session = async_sessionmaker(engine, expire_on_commit=False)

    async with async_session() as session:
        # Проверим, есть ли уже уроки
        from sqlalchemy import select
        result = await session.execute(select(LessonORM))
        if result.scalars().first():
            print("Уроки уже есть, пропускаем")
            await engine.dispose()
            return

        lessons = [
            LessonORM(
                title="Приветствия и знакомство",
                content="Привет! На этом уроке ты выучишь базовые фразы:\n\n"
                        "• Hello! / Hi! — Привет!\n"
                        "• What's your name? — Как тебя зовут?\n"
                        "• My name is... — Меня зовут...\n"
                        "• Nice to meet you! — Рад познакомиться!\n\n"
                        "Попробуй составить свою фразу!",
                level="A1",
                category="Базовый английский",
                order_num=1,
            ),
            LessonORM(
                title="Глагол to be",
                content="Глагол to be — самый важный в английском!\n\n"
                        "I <b>am</b> — я есть\n"
                        "You <b>are</b> — ты есть\n"
                        "He/She/It <b>is</b> — он/она/оно есть\n\n"
                        "Примеры:\n"
                        "• I am a student — Я студент\n"
                        "• She is happy — Она счастлива",
                level="A1",
                category="Грамматика",
                order_num=2,
            ),
            LessonORM(
                title="Артикли a / an / the",
                content="Артикли — маленькие слова перед существительными.\n\n"
                        "<b>a / an</b> — неопределённый (любой один)\n"
                        "• a book — какая-то книга\n"
                        "• an apple — какое-то яблоко\n\n"
                        "<b>the</b> — определённый (конкретный)\n"
                        "• the book — эта конкретная книга",
                level="A1",
                category="Грамматика",
                order_num=3,
            ),
        ]

        session.add_all(lessons)
        await session.commit()
        print("✅ 3 тестовых урока добавлены!")


if __name__ == "__main__":
    asyncio.run(seed())