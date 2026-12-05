from html import escape as html_escape

from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from dishka.integrations.aiogram import FromDishka

from src.application.services.vocabulary_service import VocabularyService
from src.application.services.adaptive_learning_service import AdaptiveLearningService
from src.application.services.user_service import UserService
from src.presentation.keyboards import main_menu, vocab_menu, add_word_keyboard, quality_keyboard

router = Router(name="vocabulary")

# Кнопки, которые не должны попадать в FSM-хендлеры
NAV_BUTTONS = {"❌ Отмена", "🔙 Назад"}


class AddWordFSM(StatesGroup):
    word = State()
    translation = State()
    context = State()


class ReviewFSM(StatesGroup):
    reviewing = State()


# ═══════════════════════════════════════════════
# Главное меню словаря
# ═══════════════════════════════════════════════
@router.message(F.text == "🧠 Словарь")
async def vocab_main(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "🧠 <b>Словарь</b>\n\n"
        "Добавляй слова и повторяй их по алгоритму <b>SM-2</b>.\n"
        "Чем лучше помнишь — тем реже показываю. 🔁",
        reply_markup=vocab_menu(),
        parse_mode="HTML",
    )


# ═══════════════════════════════════════════════
# 📋 Мои слова
# ═══════════════════════════════════════════════
@router.message(F.text == "📋 Мои слова")
async def my_words(message: Message, vocab_service: FromDishka[VocabularyService]):
    """Показывает ВЕСЬ словарь пользователя (а не только слова на повторение)."""
    user_id = message.from_user.id
    words = await vocab_service.get_all_words(user_id, limit=50)
    if not words:
        await message.answer(
            "📭 <b>Словарь пуст</b>\n\n"
            "Нажми <b>➕ Добавить слово</b>, чтобы начать!",
            reply_markup=vocab_menu(),
            parse_mode="HTML",
        )
        return

    total = await vocab_service.count_words(user_id)
    due = await vocab_service.count_due_words(user_id)

    text = (
        "📋 <b>Твой словарь</b>\n\n"
        f"Всего слов: <b>{total}</b> · 🔄 На повторение сейчас: <b>{due}</b>\n\n"
    )
    for i, w in enumerate(words[:20], 1):
        text += (
            f"{i}. <b>{html_escape(w.word, quote=False)}</b>"
            f" — {html_escape(w.translation, quote=False)}\n"
        )

    if total > 20:
        text += f"\n<i>...и ещё {total - 20} слов</i>"
    if due:
        text += "\n\n💡 Нажми <b>🔄 Повторение</b>, чтобы закрепить слова."

    await message.answer(text, reply_markup=vocab_menu(), parse_mode="HTML")


# ═══════════════════════════════════════════════
# ➕ Добавить слово (FSM)
# ═══════════════════════════════════════════════
@router.message(F.text == "➕ Добавить слово")
async def add_word_start(message: Message, state: FSMContext):
    await state.set_state(AddWordFSM.word)
    await message.answer(
        "➕ <b>Добавление слова</b>\n\n"
        "Введи <b>английское слово</b> или фразу:",
        reply_markup=add_word_keyboard(),
        parse_mode="HTML",
    )


@router.message(AddWordFSM.word, F.text.not_in(NAV_BUTTONS))
async def add_word_translation(message: Message, state: FSMContext):
    await state.update_data(word=message.text.strip())
    await state.set_state(AddWordFSM.translation)
    await message.answer(
        "✏️ Теперь введи <b>перевод</b> на русский:",
        reply_markup=add_word_keyboard(),
        parse_mode="HTML",
    )


@router.message(AddWordFSM.translation, F.text.not_in(NAV_BUTTONS))
async def add_word_context(message: Message, state: FSMContext):
    await state.update_data(translation=message.text.strip())
    await state.set_state(AddWordFSM.context)
    await message.answer(
        "📝 Добавь <b>контекст</b> (предложение) или нажми <b>⏭ Пропустить</b>:",
        reply_markup=add_word_keyboard(),
        parse_mode="HTML",
    )


@router.message(AddWordFSM.context, F.text.not_in(NAV_BUTTONS))
async def add_word_finish(
    message: Message,
    state: FSMContext,
    vocab_service: FromDishka[VocabularyService],
    user_service: FromDishka[UserService],
):
    data = await state.get_data()
    word = data["word"]
    translation = data["translation"]
    context = message.text.strip()

    if context == "⏭ Пропустить":
        context = None

    await vocab_service.add_word(
        user_id=message.from_user.id,
        word=word,
        translation=translation,
        context=context,
    )
    await user_service.award_xp(message.from_user.id, 5)

    await state.clear()

    ctx_text = f"<i>Контекст:</i> {context}\n\n" if context else "\n"
    await message.answer(
        f"✅ <b>Слово добавлено!</b>\n\n"
        f"<b>{word}</b> — {translation}\n"
        f"{ctx_text}"
        f"📅 Следующее повторение: <b>завтра</b>",
        reply_markup=vocab_menu(),
        parse_mode="HTML",
    )


# ═══════════════════════════════════════════════
# 🔄 Повторение (SM-2)
# ═══════════════════════════════════════════════
@router.message(F.text == "🔄 Повторение")
async def start_review(
    message: Message,
    state: FSMContext,
    vocab_service: FromDishka[VocabularyService],
):
    await _start_review(message, state, vocab_service, message.from_user.id)


@router.callback_query(F.data == "vocab:review")
async def review_from_reminder(
    callback: CallbackQuery,
    state: FSMContext,
    vocab_service: FromDishka[VocabularyService],
):
    """Переход в повторение из inline-кнопки напоминания планировщика."""
    await callback.answer()
    # user_id берём из callback.from_user: у callback.message отправитель — бот.
    await _start_review(callback.message, state, vocab_service, callback.from_user.id)


async def _start_review(
    message: Message,
    state: FSMContext,
    vocab_service: VocabularyService,
    user_id: int,
) -> None:
    words = await vocab_service.get_due_words(user_id, limit=1)
    if not words:
        await message.answer(
            "🎉 <b>Все слова повторены!</b>\n\n"
            "Приходи позже — я напомню, когда придёт время.",
            reply_markup=vocab_menu(),
            parse_mode="HTML",
        )
        return

    word = words[0]
    await state.set_state(ReviewFSM.reviewing)
    await state.update_data(word_id=word.id)

    text = (
        f"🔄 <b>Повторение</b>\n\n"
        f"Как переводится слово:\n\n"
        f"<b>{word.word}</b>\n\n"
    )
    if getattr(word, "context", None):
        text += f"<i>Контекст:</i> {word.context}\n\n"

    text += (
        "Оцени, насколько хорошо помнишь:\n"
        "<i>1 — не помню | 2 — с трудом | 3 — норм | 4 — хорошо | 5 — идеально</i>"
    )

    await message.answer(text, reply_markup=quality_keyboard(), parse_mode="HTML")


@router.message(ReviewFSM.reviewing, F.text.in_(["1", "2", "3", "4", "5"]))
async def review_answer(
    message: Message,
    state: FSMContext,
    vocab_service: FromDishka[VocabularyService],
    user_service: FromDishka[UserService],
    adaptive_service: FromDishka[AdaptiveLearningService],
):
    data = await state.get_data()
    word_id = data["word_id"]
    quality = int(message.text)

    await vocab_service.review_word(word_id, quality)
    await adaptive_service.record_skill_answer(message.from_user.id, "vocabulary", quality >= 4)
    await user_service.award_xp(message.from_user.id, 3 if quality < 4 else 7)

    # Квест дня «повтори 5 слов».
    try:
        from src.application.services.engagement_service import EngagementService
        finished = await EngagementService(vocab_service._uow).record_quest_progress(message.from_user.id, "vocab")
        for f in finished:
            await message.answer(f"🎯 <b>Квест выполнен!</b> {f['description']} — +{f['reward_xp']} XP", parse_mode="HTML")
    except Exception:
        pass

    if quality >= 4:
        feedback = "🟢 Отлично! Следующее повторение через несколько дней."
    elif quality == 3:
        feedback = "🟡 Хорошо, повторим через день."
    else:
        feedback = "🔴 Нужно повторить! Покажу снова скоро."

    await message.answer(feedback, parse_mode="HTML")

    # Сразу следующее слово
    words = await vocab_service.get_due_words(message.from_user.id, limit=1)
    if not words:
        await state.clear()
        await message.answer(
            "🎉 <b>Все слова повторены!</b>",
            reply_markup=vocab_menu(),
            parse_mode="HTML",
        )
        return

    word = words[0]
    await state.update_data(word_id=word.id)

    text = (
        f"🔄 <b>Следующее слово:</b>\n\n"
        f"<b>{word.word}</b>\n\n"
    )
    if getattr(word, "context", None):
        text += f"<i>Контекст:</i> {word.context}\n\n"
    text += "Оцени качество запоминания (1–5):"

    await message.answer(text, reply_markup=quality_keyboard(), parse_mode="HTML")


# ═══════════════════════════════════════════════
# ❌ Отмена / Назад
# ═══════════════════════════════════════════════
@router.message(F.text == "❌ Отмена")
async def cancel_action(message: Message, state: FSMContext):
    current = await state.get_state()
    if current is not None:
        await state.clear()
        await message.answer(
            "❌ Действие отменено.",
            reply_markup=vocab_menu(),
            parse_mode="HTML",
        )
    else:
        await message.answer(
            "👋 Возвращаемся в главное меню.",
            reply_markup=main_menu(),
            parse_mode="HTML",
        )


@router.message(F.text == "🔙 Назад")
async def back_to_main(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "👋 Главное меню.",
        reply_markup=main_menu(),
        parse_mode="HTML",
    )
