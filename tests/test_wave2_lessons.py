"""Тесты Волны 2: генерация уроков, кэш, банк вопросов, адаптивный подбор."""
import json

import pytest

from src.application.services.lesson_ai import _extract_json, validate_lesson_payload
from src.application.services.lesson_content_service import LessonContentService
from src.infrastructure.db.models.lesson_orm import LessonORM


def _payload(n_questions=10):
    return {
        "content": "📌 Правило\n" + ("Reported speech explanation. " * 30),
        "questions": [
            {"question": f"Q{i}?", "options": ["a", "b", "c", "d"], "correct": i % 4,
             "explanation": "потому что", "difficulty": (i % 3) + 1}
            for i in range(n_questions)
        ],
    }


class FakeAI:
    def __init__(self, payload=None, fail=False):
        self.calls = 0
        self._payload = payload or _payload()
        self._fail = fail

    async def chat(self, messages, temperature=0.7, max_tokens=500, **kwargs):
        self.calls += 1
        if self._fail:
            raise RuntimeError("AI down")
        return json.dumps(self._payload, ensure_ascii=False)


async def _make_lesson(uow) -> int:
    async with uow:
        lesson = LessonORM(title="Reported speech", content="stub", level="B2", category="grammar")
        uow._session.add(lesson)
        await uow._session.flush()
        return lesson.id


def test_validate_payload_ok():
    data = validate_lesson_payload(_payload())
    assert len(data["questions"]) == 10
    assert data["content"].startswith("📌")


def test_validate_rejects_short_content():
    p = _payload()
    p["content"] = "too short"
    with pytest.raises(ValueError):
        validate_lesson_payload(p)


def test_validate_rejects_bad_question():
    p = _payload()
    p["questions"][0]["correct"] = 9
    with pytest.raises(ValueError):
        validate_lesson_payload(p)


def test_shuffle_preserves_correct_answer():
    from src.application.services.lesson_ai import _shuffle_options

    q = {"options": ["right", "w1", "w2", "w3"], "correct": 0}
    seen_positions = set()
    for _ in range(30):
        s = _shuffle_options(q)
        assert s["options"][s["correct"]] == "right"
        seen_positions.add(s["correct"])
    # За 30 перемешиваний правильный ответ должен побывать на разных позициях.
    assert len(seen_positions) >= 3


def test_validate_distributes_correct_positions():
    data = validate_lesson_payload(_payload())
    positions = {q["correct"] for q in data["questions"]}
    # Все вопросы с correct=0 в фикстуре? Нет: i%4. Но даже если AI вернул
    # все нули — шафл должен разбросать позиции.
    assert len(positions) >= 2

def test_extract_json_with_wrappers():
    raw = "Here is a lesson:\n```json\n" + json.dumps({"a": 1}) + "\n```"
    assert _extract_json(raw) == {"a": 1}


async def test_ensure_content_generates_and_caches(uow):
    lesson_id = await _make_lesson(uow)
    ai = FakeAI()
    svc = LessonContentService(uow, ai)
    content = await svc.ensure_content(lesson_id)
    assert content and "Reported speech" in content
    assert ai.calls == 1
    # Второй вызов — из кэша, без AI.
    content2 = await svc.ensure_content(lesson_id)
    assert content2 == content
    assert ai.calls == 1
    # Банк вопросов создан.
    tests = await uow.lessons.get_tests_by_lesson(lesson_id)
    assert len(tests) == 10
    assert all(t.source == "ai" for t in tests)


async def test_pick_five_random_from_bank(uow):
    lesson_id = await _make_lesson(uow)
    svc = LessonContentService(uow, FakeAI())
    await svc.ensure_content(lesson_id)
    picked = await svc.pick_test_questions(lesson_id)
    assert len(picked) == 5
    ids = {t["id"] for t in picked}
    assert len(ids) == 5  # без дублей


async def test_adaptive_difficulty_by_mastery(uow):
    lesson_id = await _make_lesson(uow)
    svc = LessonContentService(uow, FakeAI())
    await svc.ensure_content(lesson_id)
    easy = await svc.pick_test_questions(lesson_id, mastery=10)
    hard = await svc.pick_test_questions(lesson_id, mastery=90)
    # При низком mastery приоритет лёгким, при высоком — сложным.
    assert sum(t["difficulty"] == 1 for t in easy) >= sum(t["difficulty"] == 1 for t in hard)
    assert sum(t["difficulty"] == 3 for t in hard) >= sum(t["difficulty"] == 3 for t in easy)


async def test_pick_returns_fsm_ready_dicts(uow):
    """Регрессия: снапшоты вопросов для FSM — plain dict с полями хендлера.

    История бага: `start_test` ждал ORM-объекты (`t.id`, `t.options`) и падал
    с AttributeError, когда pick_test_questions вернул dict. Снапшот должен
    быть JSON-сериализуемым (persistent FSM) и хранить корректный индекс.
    """
    lesson_id = await _make_lesson(uow)
    svc = LessonContentService(uow, FakeAI())
    await svc.ensure_content(lesson_id)
    picked = await svc.pick_test_questions(lesson_id)

    required = {"id", "lesson_id", "question", "options", "correct", "explanation"}
    for q in picked:
        assert isinstance(q, dict)  # именно dict, а не ORM-объект
        assert required <= q.keys()
        assert 0 <= q["correct"] < len(q["options"])

    # Снапшот должен пережить JSON-раундтрип persistent-хранилища FSM.
    restored = json.loads(json.dumps(picked))
    for original, rehydrated in zip(picked, restored, strict=True):
        assert rehydrated["options"][rehydrated["correct"]] == original["options"][original["correct"]]


async def test_ai_failure_keeps_old_content(uow):
    lesson_id = await _make_lesson(uow)
    svc = LessonContentService(uow, FakeAI(fail=True))
    with pytest.raises(RuntimeError):
        await svc.ensure_content(lesson_id)
    lesson = await uow.lessons.get_by_id(lesson_id)
    assert lesson.full_content is None  # ничего битого не сохранено
