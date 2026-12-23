from aiogram.types import (
    KeyboardButton,
    ReplyKeyboardMarkup,
)


# ═══════════════════════════════════════════════
# ГЛАВНОЕ МЕНЮ
# ═══════════════════════════════════════════════
def main_menu(stage: str = "graduate") -> ReplyKeyboardMarkup:
    """Прогрессивное меню: новичок видит 6 кнопок, полный набор — после онбординга."""
    if stage in ("new", "demo_done"):
        rows = [
            [KeyboardButton(text="📚 Уроки"), KeyboardButton(text="🎙 Произношение")],
            [KeyboardButton(text="🤖 AI-чат"), KeyboardButton(text="🧠 Словарь")],
            [KeyboardButton(text="📅 План дня"), KeyboardButton(text="👤 Профиль")],
            [KeyboardButton(text="🔗 Пригласить друга")],
            [KeyboardButton(text="✨ Все возможности")],
        ]
    elif stage in ("tested", "lesson_done"):
        rows = [
            [KeyboardButton(text="📚 Уроки"), KeyboardButton(text="🧠 Словарь")],
            [KeyboardButton(text="🤖 AI-чат"), KeyboardButton(text="🎙 Произношение")],
            [KeyboardButton(text="🎯 Дуэли"), KeyboardButton(text="🧩 Грамматика-квиз")],
            [KeyboardButton(text="🎵 Песни"), KeyboardButton(text="🗝️ Escape Room")],
            [KeyboardButton(text="📅 План дня"), KeyboardButton(text="👤 Профиль")],
            [KeyboardButton(text="🔗 Пригласить друга")],
            [KeyboardButton(text="✨ Все возможности")],
        ]
    else:
        rows = [
            [KeyboardButton(text="📚 Уроки"), KeyboardButton(text="🧠 Словарь")],
            [KeyboardButton(text="🤖 AI-чат"), KeyboardButton(text="🎯 Дуэли")],
            [KeyboardButton(text="🗝️ Escape Room"), KeyboardButton(text="🧩 Грамматика-квиз")],
            [KeyboardButton(text="🎵 Песни"), KeyboardButton(text="👤 Профиль")],
            [KeyboardButton(text="🏆 Турниры"), KeyboardButton(text="🧭 Мой уровень")],
            [KeyboardButton(text="🧠 Knowledge Map"), KeyboardButton(text="📊 Прогресс")],
            [KeyboardButton(text="🏆 Топ"), KeyboardButton(text="⭐ Купить Premium")],
            [KeyboardButton(text="🎙 Произношение"), KeyboardButton(text="📅 План дня")],
            [KeyboardButton(text="👑 Лига Чемпионов"), KeyboardButton(text="🔗 Пригласить друга")],
        ]
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


# ═══════════════════════════════════════════════
# СЛОВАРЬ
# ═══════════════════════════════════════════════
def vocab_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📋 Мои слова"), KeyboardButton(text="🔄 Повторение")],
            [KeyboardButton(text="➕ Добавить слово"), KeyboardButton(text="✏️ Редактировать")],
            [KeyboardButton(text="🔍 Найти слово")],
            [KeyboardButton(text="🔙 Назад")],
        ],
        resize_keyboard=True,
    )


def add_word_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="⏭ Пропустить")],
            [KeyboardButton(text="❌ Отмена")],
        ],
        resize_keyboard=True,
    )


def edit_word_keyboard(allow_skip: bool = False) -> ReplyKeyboardMarkup:
    """Клавиатура ввода при редактировании слова (⏭ Пропустить — очистить)."""
    rows = []
    if allow_skip:
        rows.append([KeyboardButton(text="⏭ Пропустить")])
    rows.append([KeyboardButton(text="❌ Отмена")])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def quality_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="1"),
                KeyboardButton(text="2"),
                KeyboardButton(text="3"),
                KeyboardButton(text="4"),
                KeyboardButton(text="5"),
            ],
            [KeyboardButton(text="❌ Отмена")],
        ],
        resize_keyboard=True,
    )


# ═══════════════════════════════════════════════
# AI-ЧАТ
# ═══════════════════════════════════════════════
def ai_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="💬 Свободный чат"), KeyboardButton(text="🎭 Ролевая игра")],
            [KeyboardButton(text="✍️ Проверка эссе")],
            [KeyboardButton(text="🔙 Назад")],
        ],
        resize_keyboard=True,
    )


def roleplay_menu() -> ReplyKeyboardMarkup:
    from src.application.services.roleplay_scenes import scene_labels

    labels = scene_labels()
    rows = [[KeyboardButton(text=t) for t in labels[i:i + 2]] for i in range(0, len(labels), 2)]
    rows.append([KeyboardButton(text="🔙 Назад")])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def back_to_ai_menu_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🔙 Назад")],
        ],
        resize_keyboard=True,
    )


# ═══════════════════════════════════════════════
# ДУЭЛИ
# ═══════════════════════════════════════════════
def duel_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="⚔️ Создать дуэль"), KeyboardButton(text="🔍 Найти дуэль")],
            [KeyboardButton(text="📋 Мои дуэли")],
            [KeyboardButton(text="🔙 Назад")],
        ],
        resize_keyboard=True,
    )
