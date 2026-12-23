"""Выбор уроков под уровень ученика: выше его уровня не показываем."""
from __future__ import annotations

CEFR_ORDER = ("A1", "A2", "B1", "B2", "C1", "C2")


def level_index(level: str | None) -> int:
    """Индекс уровня CEFR (неизвестный/пустой → A2)."""
    return CEFR_ORDER.index(level) if level in CEFR_ORDER else CEFR_ORDER.index("A2")


async def pick_lessons_for_user(user_id, assessment_service, adaptive_service, limit: int = 5):
    """Уроки не выше уровня ученика: сначала его уровень, затем ниже.

    Жёстко отсекаем уроки выше уровня — независимо от алгоритма рекомендаций.
    Возвращает (profile, user_level, lessons).
    """
    profile = await assessment_service.get_profile(user_id)
    user_level = profile.cefr_level if profile else "A2"
    max_idx = level_index(user_level)

    candidates = await adaptive_service.recommend_lessons(user_id, limit=limit * 3)
    if not candidates:
        candidates = await assessment_service.recommended_lessons(user_id)

    lessons = [l for l in candidates if level_index(getattr(l, "level", "A2")) <= max_idx]
    lessons.sort(
        key=lambda l: (abs(level_index(getattr(l, "level", "A2")) - max_idx), getattr(l, "order_num", 0))
    )
    return profile, user_level, lessons[:limit]
