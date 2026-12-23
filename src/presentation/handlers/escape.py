"""Escape Room: грамматическая тюрьма."""
import difflib

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from dishka.integrations.aiogram import FromDishka

from src.application.services.user_service import UserService
from src.presentation.keyboards import main_menu

router = Router(name="escape")

# Кнопки навигации/меню не должны засчитываться как ответ в игре
# (аналогично vocabulary.py / songs.py).
NAV_BUTTONS = {
    "🔙 Назад", "❌ Отмена", "⏭ Пропустить",
    "📚 Уроки", "🧠 Словарь", "🤖 AI-чат", "🎯 Дуэли",
    "🗝️ Escape Room", "🧩 Грамматика-квиз", "🎵 Песни", "👤 Профиль",
    "🏆 Турниры", "🏆 Турнир", "🧭 Мой уровень", "🧠 Knowledge Map", "📊 Прогресс",
    "📋 Мои слова", "🔄 Повторение", "➕ Добавить слово",
    "💬 Свободный чат", "🎭 Ролевая игра", "✍️ Проверка эссе",
    "☕ Заказ в кафе", "💼 Деловая встреча", "🎤 Интервью",
    "⚔️ Создать дуэль", "🔍 Найти дуэль", "📋 Мои дуэли", "✅ Готов",
    "⭐ Купить Premium", "🔗 Пригласить друга",
}


# ═══════════════════════════════════════════════
# ДАННЫЕ КОМНАТЫ
# ═══════════════════════════════════════════════
ESCAPE_ROOM = {
    "name": "🗝️ Грамматическая тюрьма",
    "description": (
        "Ты очнулся в камере, где все двери заперты грамматическими замками. "
        "На стене надпись: «Собери правильные формы глаголов — и выйдешь». "
        "Реши 5 загадок, чтобы выбраться!"
    ),
    "puzzles": [
        {
            "question": "The key is where the sun never ___ (shine).",
            "answer": "shines",
            "hint": "Present Simple, 3-е лицо ед.ч.",
        },
        {
            "question": "I ___ (wait) here for 2 hours when you arrived.",
            "answer": "had been waiting",
            "hint": "Past Perfect Continuous",
        },
        {
            "question": "If I ___ (be) you, I would study harder.",
            "answer": "were",
            "hint": "Второй тип условных предложений",
        },
        {
            "question": "By next year, she ___ (finish) her degree.",
            "answer": "will have finished",
            "hint": "Future Perfect",
        },
        {
            "question": "The book ___ (write) by Shakespeare in 1603.",
            "answer": "was written",
            "hint": "Passive Voice, Past Simple",
        },
    ],
}


class EscapeFSM(StatesGroup):
    in_escape = State()


def _puzzle_kb(num: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💡 Подсказка", callback_data=f"ehint:{num}")],
            [InlineKeyboardButton(text="🏳 Сдаться", callback_data="egiveup")],
        ]
    )


async def _show_puzzle(message: Message, num: int) -> None:
    puzzles = ESCAPE_ROOM["puzzles"]
    p = puzzles[num]
    text = (
        f"🔒 <b>Загадка {num + 1}/{len(puzzles)}</b>\n\n"
        f"{p['question']}\n\n"
        f"<i>Введи правильную форму слова в скобках.</i>"
    )
    await message.answer(text, reply_markup=_puzzle_kb(num), parse_mode="HTML")


# ═══════════════════════════════════════════════
# Меню
# ═══════════════════════════════════════════════
@router.message(F.text == "🗝️ Escape Room")
async def escape_menu(message: Message, state: FSMContext):
    await state.clear()
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="▶️ Начать побег", callback_data="escape:start")],
            [InlineKeyboardButton(text="📜 Правила", callback_data="escape:rules")],
        ]
    )
    await message.answer(
        f"<b>{ESCAPE_ROOM['name']}</b>\n\n{ESCAPE_ROOM['description']}",
        reply_markup=kb,
        parse_mode="HTML",
    )


@router.callback_query(F.data == "escape:rules")
async def rules(callback: CallbackQuery):
    await callback.message.answer(
        "📜 <b>Правила:</b>\n\n"
        "• Я даю предложение с пропуском — в скобках инфинитив\n"
        "• Введи правильную форму слова сообщением\n"
        "• Небольшие опечатки прощаю (проверяю на похожесть)\n"
        "• Застрял — жми «💡 Подсказку»\n"
        "• Всего 5 загадок. Удачи! 🍀",
        parse_mode="HTML",
    )
    await callback.answer()


# ═══════════════════════════════════════════════
# Игра
# ═══════════════════════════════════════════════
@router.callback_query(F.data == "escape:start")
async def start_escape(callback: CallbackQuery, state: FSMContext):
    await state.set_state(EscapeFSM.in_escape)
    await state.update_data(puzzle=0)
    await callback.answer("Двери захлопнулись... 🔒")
    await _show_puzzle(callback.message, 0)


@router.callback_query(F.data.startswith("ehint:"))
async def hint(callback: CallbackQuery):
    num = int(callback.data.split(":")[1])
    p = ESCAPE_ROOM["puzzles"][num]
    await callback.message.answer(
        f"💡 <b>Подсказка:</b> {p['hint']}",
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data == "egiveup")
async def give_up(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.answer()
    await callback.message.answer(
        "🏳 <b>Ты сдался...</b>\n\n"
        "Двери тюрьмы снова заперлись за тобой. "
        "Соберись с духом и попробуй снова!",
        reply_markup=main_menu(),
        parse_mode="HTML",
    )


@router.message(EscapeFSM.in_escape, F.text, F.text.not_in(NAV_BUTTONS))
async def answer(message: Message, state: FSMContext, user_service: FromDishka[UserService]):
    data = await state.get_data()
    num = data["puzzle"]
    puzzles = ESCAPE_ROOM["puzzles"]
    p = puzzles[num]

    user_answer = message.text.strip().lower()
    correct = p["answer"].lower()

    is_exact = user_answer == correct
    is_fuzzy = not is_exact and difflib.SequenceMatcher(
        None, user_answer, correct
    ).ratio() >= 0.85

    if not (is_exact or is_fuzzy):
        await message.answer(
            "❌ <b>Замок не поддался...</b>\n\n"
            "Попробуй другую форму слова!",
            reply_markup=_puzzle_kb(num),
            parse_mode="HTML",
        )
        return

    num += 1
    if num >= len(puzzles):
        await state.clear()
        from src.application.services import antifarm_service

        uow = user_service._uow
        if await antifarm_service.can_award(uow, message.from_user.id, "escape"):
            await user_service.award_xp(message.from_user.id, 100)
            xp_line = "\n\n⭐ +100 XP"
        else:
            xp_line = "\n\n⏳ XP за побег уже получен — следующая награда через несколько часов."
        await antifarm_service.mark_awarded(uow, message.from_user.id, "escape")
        await user_service.unlock_achievement(message.from_user.id, "escape_room")
        await message.answer(
            "🎉 <b>ПОБЕГ УДАЛСЯ!</b>\n\n"
            "Последний замок щёлкнул, дверь распахнулась. "
            "Ты свободен, грамматический гений! 🗝️✨" + xp_line,
            reply_markup=main_menu(),
            parse_mode="HTML",
        )
        return

    await state.update_data(puzzle=num)
    await message.answer(
        "✅ <b>Верно!</b> Замок щёлкнул, ты продвигаешься дальше...",
        parse_mode="HTML",
    )
    await _show_puzzle(message, num)


@router.message(EscapeFSM.in_escape, ~F.text.in_(NAV_BUTTONS))
async def answer_non_text(message: Message):
    """Стикеры/фото/голосовые в игре: подсказка вместо падения."""
    await message.answer(
        "🗝️ Введи правильную форму слова <b>текстом</b>.",
        parse_mode="HTML",
    )
