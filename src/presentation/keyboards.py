from aiogram.types import (
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)


# ═══════════════════════════════════════════════
# ГЛАВНОЕ МЕНЮ
# ═══════════════════════════════════════════════
def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📚 Уроки"), KeyboardButton(text="🧠 Словарь")],
            [KeyboardButton(text="🤖 AI-чат"), KeyboardButton(text="🎯 Дуэли")],
            [KeyboardButton(text="🗝️ Escape Room"), KeyboardButton(text="🧩 Грамматика-квиз")],
            [KeyboardButton(text="🎵 Песни"), KeyboardButton(text="👤 Профиль")],
            [KeyboardButton(text="🏆 Турниры"), KeyboardButton(text="🧭 Мой уровень")],
            [KeyboardButton(text="🧠 Knowledge Map"), KeyboardButton(text="📊 Прогресс")],
        ],
        resize_keyboard=True,
    )


# ═══════════════════════════════════════════════
# СЛОВАРЬ
# ═══════════════════════════════════════════════
def vocab_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📋 Мои слова"), KeyboardButton(text="🔄 Повторение")],
            [KeyboardButton(text="➕ Добавить слово")],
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
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="☕ Заказ в кафе"), KeyboardButton(text="💼 Деловая встреча")],
            [KeyboardButton(text="🎤 Интервью")],
            [KeyboardButton(text="🔙 Назад")],
        ],
        resize_keyboard=True,
    )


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


def duel_answer_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="✅ Готов"), KeyboardButton(text="❌ Отмена")],
        ],
        resize_keyboard=True,
    )


def back_to_duel_menu_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="❌ Отмена"), KeyboardButton(text="🔙 Назад")],
        ],
        resize_keyboard=True,
    )