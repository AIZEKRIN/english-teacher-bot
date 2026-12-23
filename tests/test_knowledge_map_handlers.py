"""Хендлер-тесты Knowledge Map: рендер/пагинация и тонкие хендлеры.

Чистые функции `_bar/_render/_keyboard` проверяем напрямую, хендлеры — с
подменным AdaptiveLearningService (без БД).
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from src.presentation.handlers.knowledge_map import (
    PAGE_SIZE,
    _bar,
    _keyboard,
    _render,
    knowledge_map_page,
    next_learning,
    next_learning_translate,
    show_knowledge_map,
)

SUMMARY = {"average": 50, "mastered": 1, "learning": 2, "weak": 3, "due": 4}


def _point(i: int, mastery: int = 50, due: bool = False):
    return SimpleNamespace(
        title=f"Node {i}", level="B1", skill="grammar", mastery=mastery, due=due
    )


# ─── Чистые функции ───

def test_bar_reflects_percentage():
    assert _bar(0) == "░" * 10
    assert _bar(100) == "█" * 10
    assert _bar(50) == "█" * 5 + "░" * 5


def test_render_paginates():
    points = [_point(i) for i in range(PAGE_SIZE + 1)]  # 9 → 2 страницы
    text0 = _render(points, SUMMARY, page=0)
    text1 = _render(points, SUMMARY, page=1)
    assert "Страница 1/2" in text0
    assert "Страница 2/2" in text1
    assert "Node 8" in text1 and "Node 0" not in text1


def test_keyboard_has_nav_and_next():
    kb = _keyboard(page=0, total_pages=2)
    callbacks = [b.callback_data for row in kb.inline_keyboard for b in row]
    assert "kmap:1" in callbacks
    assert "knowledge:next" in callbacks


# ─── Хендлеры ───

def _fake_adaptive(points, summary=SUMMARY, recommendations=None):
    svc = MagicMock()
    svc.get_map = AsyncMock(return_value=points)
    svc.summary = AsyncMock(return_value=summary)
    svc.recommend_lessons = AsyncMock(return_value=recommendations or [])
    return svc


def _fake_assessment(level=None, recommended=None):
    svc = MagicMock()
    svc.get_profile = AsyncMock(return_value=SimpleNamespace(cefr_level=level) if level else None)
    svc.recommended_lessons = AsyncMock(return_value=recommended or [])
    return svc


async def test_show_knowledge_map_renders_first_page():
    msg = MagicMock()
    msg.from_user = MagicMock(id=100)
    msg.answer = AsyncMock()
    await show_knowledge_map(msg, _fake_adaptive([_point(0)]))
    assert "Knowledge Map" in msg.answer.await_args.args[0]


async def test_show_knowledge_map_empty_state_is_friendly():
    msg = MagicMock()
    msg.from_user = MagicMock(id=100)
    msg.answer = AsyncMock()
    await show_knowledge_map(msg, _fake_adaptive([]))
    assert "Пока нет данных" in msg.answer.await_args.args[0]


async def test_knowledge_map_page_clamps_and_edits():
    cb = MagicMock()
    cb.data = "kmap:5"
    cb.from_user = MagicMock(id=100)
    cb.answer = AsyncMock()
    cb.message = MagicMock()
    cb.message.edit_text = AsyncMock()
    await knowledge_map_page(cb, _fake_adaptive([_point(0)]))  # только 1 страница → clamp до 0
    cb.message.edit_text.assert_awaited()
    cb.answer.assert_awaited()


async def test_knowledge_map_page_ignores_bad_page():
    cb = MagicMock()
    cb.data = "kmap:x"
    cb.from_user = MagicMock(id=100)
    cb.answer = AsyncMock()
    cb.message = MagicMock()
    cb.message.edit_text = AsyncMock()
    await knowledge_map_page(cb, _fake_adaptive([_point(0)]))
    cb.message.edit_text.assert_not_awaited()
    cb.answer.assert_awaited_once()


async def test_next_learning_lists_recommendations():
    cb = MagicMock()
    cb.from_user = MagicMock(id=100)
    cb.answer = AsyncMock()
    cb.message = MagicMock()
    cb.message.answer = AsyncMock()
    lessons = [SimpleNamespace(title="Reported speech", level="B2", order_num=1)]
    await next_learning(cb, _fake_adaptive([], recommendations=lessons), _fake_assessment(level="B2"))
    assert "Reported speech" in cb.message.answer.await_args.args[0]


async def test_next_learning_alerts_when_empty():
    cb = MagicMock()
    cb.from_user = MagicMock(id=100)
    cb.answer = AsyncMock()
    await next_learning(cb, _fake_adaptive([], recommendations=[]), _fake_assessment(level="A2"))
    assert cb.answer.await_args.kwargs.get("show_alert") is True


async def test_next_learning_not_above_level():
    cb = MagicMock()
    cb.from_user = MagicMock(id=100)
    cb.answer = AsyncMock()
    cb.message = MagicMock()
    cb.message.answer = AsyncMock()
    lessons = [
        SimpleNamespace(title="A2 lesson", level="A2", order_num=1),
        SimpleNamespace(title="C1 too high", level="C1", order_num=2),
    ]
    await next_learning(cb, _fake_adaptive([], recommendations=lessons), _fake_assessment(level="A2"))
    text = cb.message.answer.await_args.args[0]
    assert "A2 lesson" in text
    assert "C1 too high" not in text


async def test_next_learning_has_translate_button():
    cb = MagicMock()
    cb.from_user = MagicMock(id=100)
    cb.answer = AsyncMock()
    cb.message = MagicMock()
    cb.message.answer = AsyncMock()
    lessons = [SimpleNamespace(id=5, title="Reported speech", level="B2", order_num=1)]
    await next_learning(cb, _fake_adaptive([], recommendations=lessons), _fake_assessment(level="B2"))
    kb = cb.message.answer.await_args.kwargs["reply_markup"]
    callbacks = [b.callback_data for row in kb.inline_keyboard for b in row]
    assert any(c.startswith("knext_tr:") for c in callbacks)


async def test_next_learning_translate_shows_ru():
    cb = MagicMock()
    cb.data = "knext_tr:5"
    cb.from_user = MagicMock(id=100)
    cb.answer = AsyncMock()
    cb.message = MagicMock()
    cb.message.answer = AsyncMock()
    lesson_service = MagicMock()
    lesson_service.get_lesson = AsyncMock(return_value=SimpleNamespace(title="Reported speech", level="B2"))
    await next_learning_translate(cb, lesson_service)
    assert "Косвенная речь" in cb.message.answer.await_args.args[0]
    cb.answer.assert_awaited()
