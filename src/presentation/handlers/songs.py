"""Песни: угадай пропущенное слово из текста."""
import difflib

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from dishka.integrations.aiogram import FromDishka

from src.application.services.user_service import UserService
from src.presentation.keyboards import main_menu

router = Router(name="songs")

# Кнопки навигации/меню не должны засчитываться как ответ в игре.
# Собираются из главного меню и reply-клавиатур других разделов,
# чьи роутеры подключены ниже этого (иначе FSM перехватит их текст).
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

SONGS = [
    {
        "title": "Shape of You — Ed Sheeran",
        "lyrics": "I'm in love with the ___ of you",
        "answer": "shape",
        "hint": "Форма",
    },
    {
        "title": "Let It Be — The Beatles",
        "lyrics": "When I find myself in times of ___, Mother Mary comes to me",
        "answer": "trouble",
        "hint": "Проблемы",
    },
    {
        "title": "Rolling in the Deep — Adele",
        "lyrics": "We could have ___ it all",
        "answer": "had",
        "hint": "Past Perfect",
    },
    {
        "title": "Bad Romance — Lady Gaga",
        "lyrics": "I want your ugly, I want your ___",
        "answer": "disease",
        "hint": "Болезнь",
    },
    {
        "title": "Someone Like You — Adele",
        "lyrics": "Never mind, I'll find someone like ___",
        "answer": "you",
        "hint": "Ты",
    },
]


class SongsFSM(StatesGroup):
    guessing = State()


def _menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(
                text=f"🎵 {s['title']}",
                callback_data=f"song:{i}",
            )]
            for i, s in enumerate(SONGS)
        ]
    )


# ═══════════════════════════════════════════════
# Меню песен
# ═══════════════════════════════════════════════
@router.message(F.text == "🎵 Песни")
async def songs_menu(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "🎵 <b>Угадай пропущенное слово</b>\n\n"
        "Я пришлю строку из песни с пропуском. "
        "Вставь правильное слово! У тебя 3 попытки. 🎤",
        reply_markup=_menu_kb(),
        parse_mode="HTML",
    )


# ═══════════════════════════════════════════════
# Игра
# ═══════════════════════════════════════════════
@router.callback_query(F.data.startswith("song:"))
async def start_song(callback: CallbackQuery, state: FSMContext):
    idx = int(callback.data.split(":")[1])
    song = SONGS[idx]

    await state.set_state(SongsFSM.guessing)
    await state.update_data(song_idx=idx, attempts=0)

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💡 Подсказка", callback_data=f"songhint:{idx}")],
            [InlineKeyboardButton(text="🏳 Сдаться", callback_data="songgiveup")],
        ]
    )
    await callback.message.answer(
        f"🎵 <b>{song['title']}</b>\n\n"
        f"<i>{song['lyrics']}</i>\n\n"
        "Введи пропущенное слово:",
        reply_markup=kb,
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("songhint:"))
async def song_hint(callback: CallbackQuery):
    idx = int(callback.data.split(":")[1])
    await callback.message.answer(
        f"💡 <b>Подсказка:</b> {SONGS[idx]['hint']}",
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data == "songgiveup")
async def song_give_up(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    song = SONGS[data["song_idx"]]
    await state.clear()
    await callback.answer()
    await callback.message.answer(
        f"🏳 Сдаёшься? Ладно!\n\n"
        f"Правильный ответ был: <b>{song['answer']}</b>",
        reply_markup=main_menu(),
        parse_mode="HTML",
    )


@router.message(SongsFSM.guessing, F.text, F.text.not_in(NAV_BUTTONS))
async def guess_word(message: Message, state: FSMContext, user_service: FromDishka[UserService]):
    data = await state.get_data()
    song = SONGS[data["song_idx"]]
    attempts = data["attempts"] + 1
    await state.update_data(attempts=attempts)

    user_answer = message.text.strip().lower()
    correct = song["answer"].lower()

    # Проверка: точное совпадение, нечёткое, без артиклей
    is_correct = (
        user_answer == correct
        or difflib.SequenceMatcher(None, user_answer, correct).ratio() >= 0.85
        or user_answer.replace("the ", "").replace("a ", "").strip()
        == correct.replace("the ", "").replace("a ", "").strip()
    )

    if is_correct:
        await state.clear()
        # Честная награда: +15 XP с антифарм-кулдауном (играй сколько хочешь).
        from src.application.services import antifarm_service

        uow = user_service._uow
        if await antifarm_service.can_award(uow, message.from_user.id, "songs"):
            await user_service.award_xp(message.from_user.id, 15)
            await antifarm_service.mark_awarded(uow, message.from_user.id, "songs")
        if attempts == 1:
            await message.answer(
                f"🎉 <b>С первой попытки!</b> 🔥\n\n"
                f"Правильный ответ: <b>{song['answer']}</b>\n\n"
                f"Ты настоящий меломан! 🎵",
                reply_markup=main_menu(),
                parse_mode="HTML",
            )
        else:
            await message.answer(
                f"✅ <b>Верно!</b> (с {attempts}-й попытки)\n\n"
                f"Правильный ответ: <b>{song['answer']}</b>",
                reply_markup=main_menu(),
                parse_mode="HTML",
            )
        return

    if attempts == 1:
        first = song["answer"][0].upper()
        await message.answer(
            f"❌ <b>Мимо!</b>\n\n"
            f"Подсказка: слово начинается на <b>{first}</b>\n"
            f"Осталось 2 попытки.",
            parse_mode="HTML",
        )
    elif attempts == 2:
        length = len(song["answer"])
        mask = song["answer"][0] + " _ " * (length - 1)
        await message.answer(
            f"❌ <b>Снова мимо!</b>\n\n"
            f"Последняя подсказка: <code>{mask}</code> ({length} букв)\n"
            f"Последняя попытка!",
            parse_mode="HTML",
        )
    else:
        await state.clear()
        await message.answer(
            f"😔 <b>Попытки кончились.</b>\n\n"
            f"Правильный ответ: <b>{song['answer']}</b>\n\n"
            "Попробуй другую песню! 🎵",
            reply_markup=main_menu(),
            parse_mode="HTML",
        )


@router.message(SongsFSM.guessing, ~F.text.in_(NAV_BUTTONS))
async def guess_word_non_text(message: Message):
    """Стикеры/фото/голосовые в игре: подсказка вместо падения."""
    await message.answer(
        "🎵 Введи пропущенное слово <b>текстом</b>.",
        parse_mode="HTML",
    )
