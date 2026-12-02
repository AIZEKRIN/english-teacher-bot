from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.db.models.knowledge_node_orm import KnowledgeNodeORM
from src.infrastructure.db.models.learner_knowledge_orm import LearnerKnowledgeORM


class KnowledgeRepository:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def get_nodes(self) -> list[KnowledgeNodeORM]:
        result = await self._session.execute(
            select(KnowledgeNodeORM).order_by(KnowledgeNodeORM.level, KnowledgeNodeORM.id)
        )
        return list(result.scalars().all())

    async def get_by_code(self, code: str) -> KnowledgeNodeORM | None:
        result = await self._session.execute(
            select(KnowledgeNodeORM).where(KnowledgeNodeORM.code == code)
        )
        return result.scalar_one_or_none()

    async def get_for_lesson(self, lesson_id: int) -> KnowledgeNodeORM | None:
        result = await self._session.execute(
            select(KnowledgeNodeORM).where(KnowledgeNodeORM.lesson_id == lesson_id)
        )
        return result.scalar_one_or_none()

    async def add_node(self, **kwargs) -> KnowledgeNodeORM:
        node = KnowledgeNodeORM(**kwargs)
        self._session.add(node)
        await self._session.flush()
        return node

    async def get_progress(self, user_id: int) -> list[tuple[KnowledgeNodeORM, LearnerKnowledgeORM | None]]:
        result = await self._session.execute(
            select(KnowledgeNodeORM, LearnerKnowledgeORM)
            .outerjoin(
                LearnerKnowledgeORM,
                (LearnerKnowledgeORM.node_id == KnowledgeNodeORM.id)
                & (LearnerKnowledgeORM.user_id == user_id),
            )
            .order_by(KnowledgeNodeORM.level, KnowledgeNodeORM.id)
        )
        return list(result.all())

    async def get_state(self, user_id: int, node_id: int) -> LearnerKnowledgeORM | None:
        result = await self._session.execute(
            select(LearnerKnowledgeORM).where(
                LearnerKnowledgeORM.user_id == user_id,
                LearnerKnowledgeORM.node_id == node_id,
            )
        )
        return result.scalar_one_or_none()

    async def upsert_answer(self, user_id: int, node_id: int, correct: bool) -> LearnerKnowledgeORM:
        state = await self.get_state(user_id, node_id)
        now = datetime.now(UTC)
        if state is None:
            state = LearnerKnowledgeORM(
                user_id=user_id,
                node_id=node_id,
                mastery=0,
                attempts=0,
                correct=0,
                streak=0,
            )
            self._session.add(state)

        state.attempts += 1
        state.correct += int(correct)
        state.streak = (state.streak + 1) if correct else 0
        # Быстрое обучение на старте, затем более осторожное приближение к 100.
        if correct:
            gain = 12 if state.attempts <= 3 else 8
            gain += min(6, state.streak)
            state.mastery = min(100, state.mastery + gain)
        else:
            state.mastery = max(0, state.mastery - 15)
        state.last_answer_correct = correct
        state.last_seen_at = now
        intervals = {0: 1, 1: 2, 2: 4, 3: 7, 4: 14}
        days = intervals.get(min(state.streak, 4), 30) if correct else 1
        from datetime import timedelta
        state.next_review_at = now + timedelta(days=days)
        await self._session.flush()
        return state
