import pytest

from src.application.services.adaptive_learning_service import (
    AdaptiveLearningService,
)
from src.application.unit_of_work import UnitOfWork
from src.infrastructure.db.models.lesson_orm import LessonORM


@pytest.mark.asyncio
async def test_knowledge_map_sync_and_answer(
    engine,
    session_factory,
):
    async with session_factory() as session:

        lesson = LessonORM(
            title="Present Simple",
            content="Basic grammar lesson",
            level="A1",
            category="Грамматика",
            order_num=1,
        )

        session.add(lesson)
        await session.commit()

        service = AdaptiveLearningService(
            UnitOfWork(session)
        )

        created = await service.sync_nodes()

        # Knowledge Map должна создать узлы
        assert created >= 1
