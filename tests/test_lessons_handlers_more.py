"""Тесты уроков (дополнение): список, детальный просмотр, генерация контента, назад.

Дополняет test_lessons_handlers.py (тест урока). Сервисы — лёгкие фейки.
Список уроков учитывает уровень ученика: выше его уровня не показывается.
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.presentation.handlers import lessons as ls

pytestmark = pytest.mark.asyncio

USER_ID = 100


def _lesson(id=1, title="Reported speech", level="B2", content="short", full_content=None):
    return SimpleNamespace(id=id, title=title, level=level, content=content, full_content=full_content)


def _message(user_id: int = USER_ID) -> MagicMock:
    msg = MagicMock()
    msg.from_user = MagicMock(id=user_id)
    msg.answer = AsyncMock()
    return msg


def _callback(data: str, user_id: int = USER_ID) -> MagicMock:
    cb = MagicMock()
    cb.data = data
    cb.from_user = MagicMock(id=user_id)
    cb.answer = AsyncMock()
    cb.message = MagicMock()
    cb.message.answer = AsyncMock()
    cb.message.edit_text = AsyncMock()
    cb.message.delete = AsyncMock()
    return cb


def _adaptive(lessons) -> MagicMock:
    svc = MagicMock()
    svc.recommend_lessons = AsyncMock(return_value=lessons)
    return svc


def _profile(level: str | None):
    return SimpleNamespace(cefr_level=level) if level else None


def _assessment(profile=None) -> MagicMock:
    svc = MagicMock()
    svc.get_profile = AsyncMock(return_value=profile)
    svc.recommended_lessons = AsyncMock(return_value=[])
    return svc


async def test_show_lessons_empty():
    msg = _message()
    await ls.show_lessons(msg, _assessment(), _adaptive([]))
    assert "Уроков уровня" in msg.answer.await_args.args[0]


async def test_show_lessons_lists_titles():
    msg = _message()
    await ls.show_lessons(
        msg,
        _assessment(profile=_profile("B2")),
        _adaptive([_lesson(id=1), _lesson(id=2, title="Past Perfect")]),
    )
    text = msg.answer.await_args.args[0]
    assert "Reported speech" in text and "Past Perfect" in text


async def test_show_lessons_not_above_level():
    msg = _message()
    await ls.show_lessons(
        msg,
        _assessment(profile=_profile("A2")),
        _adaptive([
            _lesson(id=1, title="A1 basics", level="A1"),
            _lesson(id=2, title="A2 lesson", level="A2"),
            _lesson(id=3, title="B1 higher", level="B1"),
            _lesson(id=4, title="C1 way high", level="C1"),
        ]),
    )
    text = msg.answer.await_args.args[0]
    assert "A1 basics" in text and "A2 lesson" in text
    assert "B1 higher" not in text and "C1 way high" not in text


async def test_show_lesson_detail_not_found():
    lesson_service = MagicMock()
    lesson_service.get_lesson = AsyncMock(return_value=None)
    cb = _callback("lesson:5")
    await ls.show_lesson_detail(cb, lesson_service, MagicMock())
    assert cb.answer.await_args.kwargs.get("show_alert") is True


async def test_show_lesson_detail_with_full_content():
    lesson_service = MagicMock()
    lesson_service.get_lesson = AsyncMock(return_value=_lesson(full_content="📖 большой материал"))
    cb = _callback("lesson:1")
    await ls.show_lesson_detail(cb, lesson_service, MagicMock())
    cb.message.edit_text.assert_awaited()
    assert "Reported speech" in cb.message.edit_text.await_args.args[0]


async def test_show_lesson_detail_generates_when_missing():
    lesson_service = MagicMock()
    lesson_service.get_lesson = AsyncMock(return_value=_lesson(full_content=None))
    content_service = MagicMock()
    content_service.ensure_content = AsyncMock(return_value="generated")
    cb = _callback("lesson:1")
    await ls.show_lesson_detail(cb, lesson_service, content_service)
    content_service.ensure_content.assert_awaited()
    cb.message.edit_text.assert_awaited()


async def test_back_to_lessons_renders_level_aware_list():
    cb = _callback("back:lessons")
    await ls.back_to_lessons(
        cb,
        _assessment(profile=_profile("B2")),
        _adaptive([_lesson(id=1)]),
    )
    text = cb.message.edit_text.await_args.args[0]
    assert "Reported speech" in text
    assert "Подобрано под уровень B2" in text


async def test_back_to_lessons_not_above_level():
    cb = _callback("back:lessons")
    await ls.back_to_lessons(
        cb,
        _assessment(profile=_profile("B1")),
        _adaptive([
            _lesson(id=1, title="A2 lesson", level="A2"),
            _lesson(id=2, title="B2 too high", level="B2"),
        ]),
    )
    text = cb.message.edit_text.await_args.args[0]
    assert "A2 lesson" in text
    assert "B2 too high" not in text
    assert "Подобрано под уровень B1" in text


async def test_back_to_lessons_empty_deletes_message():
    cb = _callback("back:lessons")
    await ls.back_to_lessons(cb, _assessment(), _adaptive([]))
    cb.message.delete.assert_awaited()


async def test_lessons_show_russian_hint():
    msg = _message()
    await ls.show_lessons(
        msg,
        _assessment(profile=_profile("B2")),
        _adaptive([_lesson(id=1, title="Reported speech"), _lesson(id=2, title="Unknown topic xyz")]),
    )
    text = msg.answer.await_args.args[0]
    assert "Косвенная речь" in text  # перевод известной темы в списке
    kb = msg.answer.await_args.kwargs["reply_markup"]
    labels = [b.text for row in kb.inline_keyboard for b in row]
    assert all(len(label) <= 30 for label in labels)  # короткие кнопки — помещаются
    assert not any("Косвенная речь" in label for label in labels)  # перевод не в кнопке (не обрезается)


async def test_lessons_hint_is_normalized():
    msg = _message()
    await ls.show_lessons(
        msg,
        _assessment(profile=_profile("B2")),
        _adaptive([_lesson(id=1, title="  reported   SPEECH  ")]),
    )
    text = msg.answer.await_args.args[0]
    assert "Косвенная речь" in text  # регистр/лишние пробелы не мешают
