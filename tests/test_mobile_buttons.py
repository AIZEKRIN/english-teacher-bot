"""Мобильная вёрстка: подписи inline-кнопок должны помещаться на телефоне.

Telegram обрезает длинные подписи многоточием «…» на узких экранах, поэтому
пользовательские кнопки держим короткими (<= MAX_LABEL символов).
"""
import ast
import pathlib
from types import SimpleNamespace

from src.presentation.handlers import lessons as ls
from src.presentation.handlers import songs

HANDLERS = pathlib.Path("src/presentation/handlers")
MAX_LABEL = 30  # запас: длиннее — «…» на узких экранах
SKIP_FILES = {"admin.py"}  # админ-панель — десктопный UI, не для пользователей


def _literal_button_labels(tree):
    """Постоянные строковые подписи InlineKeyboardButton(text="...")."""
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
        if name != "InlineKeyboardButton":
            continue
        for kw in node.keywords:
            if kw.arg == "text" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                yield node.lineno, kw.value.value


def test_no_long_inline_button_labels():
    offenders = []
    for f in HANDLERS.glob("*.py"):
        if f.name in SKIP_FILES:
            continue
        tree = ast.parse(f.read_text(encoding="utf-8-sig"))
        for line, label in _literal_button_labels(tree):
            if len(label) > MAX_LABEL:
                offenders.append(f"{f.name}:{line} ({len(label)}): {label!r}")
    assert not offenders, "Слишком длинные подписи кнопок:\n" + "\n".join(offenders)


def test_lessons_buttons_fit():
    lessons = [
        SimpleNamespace(id=1, title="Greetings & introductions", level="A1"),
        SimpleNamespace(id=2, title="Present Simple routines", level="A2"),
    ]
    _, kb = ls._lessons_text_and_keyboard(lessons)
    for row in kb.inline_keyboard:
        for b in row:
            assert len(b.text) <= MAX_LABEL, b.text


def test_songs_menu_buttons_fit():
    kb = songs._menu_kb()
    for row in kb.inline_keyboard:
        for b in row:
            assert len(b.text) <= MAX_LABEL, b.text
