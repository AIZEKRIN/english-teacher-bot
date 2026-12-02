from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from src.application.unit_of_work import UnitOfWork

CEFR_ORDER = ("A1", "A2", "B1", "B2", "C1", "C2")


@dataclass(frozen=True)
class KnowledgePoint:
    code: str
    title: str
    skill: str
    level: str
    topic: str
    mastery: int
    attempts: int
    correct: int
    due: bool
    lesson_id: int | None


class AdaptiveLearningService:
    """Knowledge Map + adaptive selection.

    Не пытается заменить психометрическую модель: mastery — прикладной сигнал,
    который обновляется по реальным ответам ученика и используется для выбора
    следующего материала.
    """

    def __init__(self, uow: UnitOfWork):
        self._uow = uow

    @staticmethod
    def _is_due(next_review_at, now: datetime | None = None) -> bool:
        """Сравнивает даты безопасно для SQLite (naive) и PostgreSQL (aware)."""
        if not next_review_at:
            return True
        now = now or datetime.now(UTC)
        if next_review_at.tzinfo is None:
            next_review_at = next_review_at.replace(tzinfo=UTC)
        return next_review_at <= now

    @staticmethod
    def _skill(category: str) -> str:
        value = (category or "").lower()
        if "грам" in value:
            return "grammar"
        if "словар" in value or "лекс" in value:
            return "vocabulary"
        if "ауд" in value or "listening" in value:
            return "listening"
        if "говор" in value or "speaking" in value:
            return "speaking"
        return "general"

    async def sync_nodes(self) -> int:
        """Создаёт базовые skill-ноды и knowledge node для каждого урока."""
        async with self._uow:
            lessons = await self._uow.lessons.get_all()
            created = 0
            for skill, title in (("grammar", "Грамматика"), ("vocabulary", "Лексика"), ("listening", "Аудирование"), ("speaking", "Говорение")):
                code = f"skill:{skill}"
                if not await self._uow.knowledge.get_by_code(code):
                    await self._uow.knowledge.add_node(
                        code=code, title=title, skill=skill, level="A1", topic=title,
                        description=f"Общий прогресс навыка: {title}.", parent_code=None,
                        prerequisites=[], lesson_id=None,
                    )
                    created += 1
            for lesson in lessons:
                code = f"lesson:{lesson.id}"
                if await self._uow.knowledge.get_by_code(code):
                    continue
                skill = getattr(lesson, "skill", None) or self._skill(lesson.category)
                await self._uow.knowledge.add_node(
                    code=code,
                    title=lesson.title,
                    skill=skill,
                    level=lesson.level if lesson.level in CEFR_ORDER else "A1",
                    topic=getattr(lesson, "topic", None) or lesson.category or "Общее",
                    description=f"Знание из урока «{lesson.title}».",
                    parent_code=f"skill:{skill}",
                    prerequisites=[],
                    lesson_id=lesson.id,
                )
                created += 1
            return created

    async def record_skill_answer(self, user_id: int, skill: str, correct: bool) -> KnowledgePoint | None:
        await self.sync_nodes()
        async with self._uow:
            node = await self._uow.knowledge.get_by_code(f"skill:{skill}")
            if node is None:
                return None
            state = await self._uow.knowledge.upsert_answer(user_id, node.id, correct)
            return KnowledgePoint(node.code, node.title, node.skill, node.level, node.topic, state.mastery, state.attempts, state.correct, self._is_due(state.next_review_at), node.lesson_id)

    async def record_answer(self, user_id: int, lesson_id: int, correct: bool) -> KnowledgePoint | None:
        async with self._uow:
            node = await self._uow.knowledge.get_for_lesson(lesson_id)
            if node is None:
                return None
            state = await self._uow.knowledge.upsert_answer(user_id, node.id, correct)
            return KnowledgePoint(
                code=node.code,
                title=node.title,
                skill=node.skill,
                level=node.level,
                topic=node.topic,
                mastery=state.mastery,
                attempts=state.attempts,
                correct=state.correct,
                due=self._is_due(state.next_review_at),
                lesson_id=node.lesson_id,
            )

    async def get_map(self, user_id: int) -> list[KnowledgePoint]:
        await self.sync_nodes()
        async with self._uow:
            rows = await self._uow.knowledge.get_progress(user_id)
            now = datetime.now(UTC)
            return [
                KnowledgePoint(
                    code=node.code,
                    title=node.title,
                    skill=node.skill,
                    level=node.level,
                    topic=node.topic,
                    mastery=state.mastery if state else 0,
                    attempts=state.attempts if state else 0,
                    correct=state.correct if state else 0,
                    due=not state or self._is_due(state.next_review_at, now),
                    lesson_id=node.lesson_id,
                )
                for node, state in rows
            ]

    async def recommend_lessons(self, user_id: int, limit: int = 5):
        """Выбирает слабые/пора повторить темы, затем ближайший уровень."""
        await self.sync_nodes()
        async with self._uow:
            rows = await self._uow.knowledge.get_progress(user_id)
            lessons = {x.id: x for x in await self._uow.lessons.get_all()}
            placement = await self._uow.placement.get(user_id)
            target_index = CEFR_ORDER.index(placement.cefr_level) if placement and placement.cefr_level in CEFR_ORDER else 0
            now = datetime.now(UTC)

            scored = []
            for node, state in rows:
                if not node.lesson_id or node.lesson_id not in lessons:
                    continue
                mastery = state.mastery if state else 0
                due = not state or self._is_due(state.next_review_at, now)
                level_index = CEFR_ORDER.index(node.level) if node.level in CEFR_ORDER else 0
                distance = abs(level_index - target_index)
                score = (100 - mastery) + (35 if due else 0) - distance * 18
                if state and state.attempts == 0:
                    score += 15
                scored.append((score, lessons[node.lesson_id]))

            scored.sort(key=lambda item: (-item[0], item[1].order_num))
            unique = []
            seen = set()
            for _, lesson in scored:
                if lesson.id in seen:
                    continue
                seen.add(lesson.id)
                unique.append(lesson)
                if len(unique) >= limit:
                    break
            return unique

    async def get_next_action(self, user_id: int) -> dict:
        """Возвращает одно наиболее полезное действие: повторить, изучить или продвинуться."""
        recs = await self.recommend_lessons(user_id, limit=1)
        if not recs:
            return {"action": "complete", "lesson": None, "reason": "Контент закончился"}
        lesson = recs[0]
        return {"action": "practice", "lesson": lesson, "reason": "Подобрано по слабым навыкам, уровню и сроку повторения"}

    async def summary(self, user_id: int) -> dict:
        points = await self.get_map(user_id)
        if not points:
            return {"total": 0, "mastered": 0, "learning": 0, "weak": 0, "due": 0, "average": 0}
        return {
            "total": len(points),
            "mastered": sum(p.mastery >= 80 for p in points),
            "learning": sum(40 <= p.mastery < 80 for p in points),
            "weak": sum(p.mastery < 40 for p in points),
            "due": sum(p.due for p in points),
            "average": round(sum(p.mastery for p in points) / len(points)),
        }
