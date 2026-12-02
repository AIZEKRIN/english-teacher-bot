from __future__ import annotations

from dataclasses import dataclass

from src.application.unit_of_work import UnitOfWork

CEFR_LEVELS = ("A1", "A2", "B1", "B2", "C1", "C2")


@dataclass(frozen=True)
class PlacementResult:
    level: str
    score: int
    total: int
    confidence: int
    skill_scores: dict[str, int]


class AssessmentService:
    """Быстрая адаптивная диагностика уровня.

    Это placement test, а не официальный экзамен CEFR. Результат используется
    как стартовая точка и автоматически уточняется по дальнейшим ответам ученика.
    """

    def __init__(self, uow: UnitOfWork):
        self._uow = uow

    async def get_profile(self, user_id: int):
        async with self._uow:
            return await self._uow.placement.get(user_id)

    async def save_result(self, user_id: int, result: PlacementResult):
        async with self._uow:
            return await self._uow.placement.save(
                user_id=user_id,
                cefr_level=result.level,
                score=result.score,
                total=result.total,
                confidence=result.confidence,
                skill_scores=result.skill_scores,
            )

    async def recommended_lessons(self, user_id: int):
        """Возвращает уроки вокруг текущего уровня, а не весь каталог подряд."""
        async with self._uow:
            profile = await self._uow.placement.get(user_id)
            lessons = await self._uow.lessons.get_all()
            completed = await self._uow.lessons.get_completed_ids(user_id)
        if profile is None:
            return [lesson for lesson in lessons if lesson.id not in completed][:5]
        level_index = CEFR_LEVELS.index(profile.cefr_level) if profile.cefr_level in CEFR_LEVELS else 0
        target = {CEFR_LEVELS[max(0, level_index - 1)], CEFR_LEVELS[level_index], CEFR_LEVELS[min(5, level_index + 1)]}
        matched = [lesson for lesson in lessons if lesson.level in target and lesson.id not in completed]
        return matched or [lesson for lesson in lessons if lesson.id not in completed][:5]

    @staticmethod
    def estimate_result(answers: list[dict]) -> PlacementResult:
        """Оценивает адаптивный тест: сложность вопроса = 1..6."""
        if not answers:
            return PlacementResult("A1", 0, 0, 0, {})

        total = len(answers)
        correct = sum(1 for a in answers if a.get("correct"))
        # Каждая следующая сложность требует устойчивого результата.
        weighted = sum(a.get("difficulty", 1) for a in answers if a.get("correct"))
        denominator = sum(a.get("difficulty", 1) for a in answers)
        ability = weighted / denominator if denominator else 0.0

        # Средняя достигнутая сложность + доля правильных ответов.
        avg_difficulty = sum(a.get("difficulty", 1) for a in answers) / total
        level_index = round((avg_difficulty - 1) + (correct / total - 0.5))
        level_index = max(0, min(5, level_index))

        # Не позволяем случайному угаданному сложному вопросу завысить уровень.
        hard_correct = [a.get("difficulty", 1) for a in answers if a.get("correct")]
        if hard_correct:
            strongest = max(hard_correct)
            if correct / total < 0.58:
                level_index = min(level_index, max(0, strongest - 2))

        level = CEFR_LEVELS[level_index]
        confidence = round(min(95, max(45, 45 + abs(ability - 0.5) * 100)))
        skills: dict[str, list[int]] = {}
        for answer in answers:
            skill = answer.get("skill", "grammar")
            bucket = skills.setdefault(skill, [0, 0])
            bucket[1] += 1
            bucket[0] += int(bool(answer.get("correct")))
        skill_scores = {
            skill: round(correct_count / total_count * 100)
            for skill, (correct_count, total_count) in skills.items()
        }
        return PlacementResult(level, correct, total, confidence, skill_scores)
