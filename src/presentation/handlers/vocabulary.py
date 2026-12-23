from datetime import datetime
from html import escape as html_escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from dishka.integrations.aiogram import FromDishka

from src.application.services.adaptive_learning_service import AdaptiveLearningService
from src.application.services.user_service import UserService
from src.application.services.vocabulary_service import VocabularyService
from src.presentation.keyboards import (
    add_word_keyboard,
    edit_word_keyboard,
    main_menu,
    quality_keyboard,
    vocab_menu,
)

router = Router(name="vocabulary")

# Кнопки, которые не должны попадать в FSM-хендлеры
NAV_BUTTONS = {"❌ Отмена", "🔙 Назад"}


class AddWordFSM(StatesGroup):
    word = State()
    translation = State()
    context = State()


class ReviewFSM(StatesGroup):
    reviewing = State()


class EditWordFSM(StatesGroup):
    editing = State()


class SearchFSM(StatesGroup):
    query = State()


LIST_PAGE_SIZE = 10


_EDIT_FIELDS = {"word": "слово", "translation": "перевод", "context": "контекст"}


def _short(text: str, limit: int = 26) -> str:
    text = str(text)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _words_page(words, total: int, due: int, page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    """Страница словаря: нумерованный список + кнопки правки + навигация."""
    pages = max(1, (total + LIST_PAGE_SIZE - 1) // LIST_PAGE_SIZE)
    page = min(max(page, 0), pages - 1)
    chunk = words[page * LIST_PAGE_SIZE:(page + 1) * LIST_PAGE_SIZE]

    lines = ["📋 <b>Твой словарь</b>", ""]
    lines.append(f"Всего слов: <b>{total}</b> · 🔄 На повторение: <b>{due}</b>")
    if pages > 1:
        lines.append(f"<i>Страница {page + 1}/{pages}</i>")
    lines.append("")
    for i, w in enumerate(chunk, page * LIST_PAGE_SIZE + 1):
        lines.append(f"{i}. <b>{html_escape(w.word, quote=False)}</b> — {html_escape(w.translation, quote=False)}")

    buttons = [
        [InlineKeyboardButton(text=f"✏️ {_short(w.word, 20)}", callback_data=f"vocab:edit:{w.id}")]
        for w in chunk
    ]
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="⬅️", callback_data=f"vocab:list:{page - 1}"))
    if page < pages - 1:
        nav.append(InlineKeyboardButton(text="➡️", callback_data=f"vocab:list:{page + 1}"))
    if nav:
        buttons.append(nav)
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=buttons)


def _edit_list_text_and_kb(words) -> tuple[str, InlineKeyboardMarkup]:
    text = "✏️ <b>Редактировать слова</b>\n\nВыбери слово для изменения:"
    buttons = [
        [InlineKeyboardButton(text=f"📝 {i}. {_short(w.word)}", callback_data=f"vocab:edit:{w.id}")]
        for i, w in enumerate(words[:20], 1)
    ]
    return text, InlineKeyboardMarkup(inline_keyboard=buttons)


def _word_card(word) -> tuple[str, InlineKeyboardMarkup]:
    ctx = html_escape(word.context, quote=False) if word.context else "—"
    text = (
        "✏️ <b>Редактирование слова</b>\n\n"
        f"🇬🇧 <b>{html_escape(word.word, quote=False)}</b> — {html_escape(word.translation, quote=False)}\n"
        f"📝 <i>Контекст:</i> {ctx}\n\n"
        "Что изменить?"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✏️ Слово", callback_data=f"vocab:edf:word:{word.id}"),
            InlineKeyboardButton(text="✏️ Перевод", callback_data=f"vocab:edf:translation:{word.id}"),
        ],
        [
            InlineKeyboardButton(text="✏️ Контекст", callback_data=f"vocab:edf:context:{word.id}"),
            InlineKeyboardButton(text="🗑 Удалить", callback_data=f"vocab:del:{word.id}"),
        ],
        [InlineKeyboardButton(text="🔁 Тренировать", callback_data=f"vocab:again:{word.id}")],
        [InlineKeyboardButton(text="⬅️ К списку", callback_data="vocab:edit_list")],
    ])
    return text, kb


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
    """Показывает словарь постранично, с кнопками быстрой правки."""
    user_id = message.from_user.id
    words = await vocab_service.get_all_words(user_id, limit=500)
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
    text, kb = _words_page(words, total, due, 0)
    await message.answer(text, reply_markup=kb, parse_mode="HTML")


@router.callback_query(F.data.startswith("vocab:list:"))
async def words_page_cb(callback: CallbackQuery, vocab_service: FromDishka[VocabularyService]):
    """Листание словаря (⬅️/➡️)."""
    raw = callback.data.split(":")[2]
    page = int(raw) if raw.isdigit() else 0
    user_id = callback.from_user.id
    words = await vocab_service.get_all_words(user_id, limit=500)
    if not words:
        await callback.message.edit_text("📭 <b>Словарь пуст</b>", parse_mode="HTML")
        await callback.answer()
        return
    total = await vocab_service.count_words(user_id)
    due = await vocab_service.count_due_words(user_id)
    text, kb = _words_page(words, total, due, page)
    try:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@router.message(F.text == "🔍 Найти слово")
async def search_start(message: Message, state: FSMContext):
    await state.set_state(SearchFSM.query)
    await message.answer(
        "🔍 <b>Поиск в словаре</b>\n\nВведи слово или перевод:",
        reply_markup=edit_word_keyboard(),
        parse_mode="HTML",
    )


@router.message(SearchFSM.query, F.text.not_in(NAV_BUTTONS))
async def search_do(message: Message, state: FSMContext, vocab_service: FromDishka[VocabularyService]):
    query = message.text.strip()
    await state.clear()
    words = await vocab_service.search_words(message.from_user.id, query, limit=20)
    if not words:
        await message.answer(
            f"🔍 Ничего не найдено по «{html_escape(query, quote=False)}».",
            reply_markup=vocab_menu(),
            parse_mode="HTML",
        )
        return
    lines = [f"🔍 <b>Найдено: {len(words)}</b>", ""]
    for i, w in enumerate(words, 1):
        lines.append(f"{i}. <b>{html_escape(w.word, quote=False)}</b> — {html_escape(w.translation, quote=False)}")
    buttons = [
        [InlineKeyboardButton(text=f"✏️ {_short(w.word, 20)}", callback_data=f"vocab:edit:{w.id}")]
        for w in words
    ]
    buttons.append([InlineKeyboardButton(text="⬅️ К списку", callback_data="vocab:list:0")])
    await message.answer(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode="HTML",
    )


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


async def _ask_word(message: Message, state: FSMContext, word) -> None:
    """Показывает слово и просит оценить, насколько помнишь (1–5)."""
    await state.set_state(ReviewFSM.reviewing)
    await state.update_data(word_id=word.id)

    text = (
        f"🔄 <b>Повторение</b>\n\n"
        f"Как переводится слово:\n\n"
        f"<b>{html_escape(word.word, quote=False)}</b>\n\n"
    )
    if getattr(word, "context", None):
        text += f"<i>Контекст:</i> {html_escape(word.context, quote=False)}\n\n"

    text += (
        "Оцени, насколько хорошо помнишь:\n"
        "<i>1 — не помню | 2 — с трудом | 3 — норм | 4 — хорошо | 5 — идеально</i>"
    )
    await message.answer(text, reply_markup=quality_keyboard(), parse_mode="HTML")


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

    await _ask_word(message, state, words[0])


@router.callback_query(F.data.startswith("vocab:again:"))
async def repeat_word(callback: CallbackQuery, state: FSMContext, vocab_service: FromDishka[VocabularyService]):
    """Повторить конкретное слово ещё раз (тренировка, без ограничений)."""
    raw = callback.data.split(":")[2]
    if not raw.isdigit():
        await callback.answer()
        return
    word = await vocab_service.get_word(int(raw), callback.from_user.id)
    if word is None:
        await callback.answer("❌ Слово не найдено", show_alert=True)
        return
    await callback.answer()
    await _ask_word(callback.message, state, word)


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

    reviewed = await vocab_service.get_word(word_id, message.from_user.id)
    was_due = bool(
        reviewed
        and (reviewed.next_review <= datetime.now() or (reviewed.repetitions or 0) == 0)
    )

    await vocab_service.review_word(word_id, quality)
    await adaptive_service.record_skill_answer(message.from_user.id, "vocabulary", quality >= 4)
    # XP и квест — только за плановое повторение (практика «Ещё раз» — без наград).
    if was_due:
        await user_service.award_xp(message.from_user.id, 3 if quality < 4 else 7)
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

    again = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🔁 Повторить ещё раз", callback_data=f"vocab:again:{word_id}")
    ]])
    await message.answer(feedback, reply_markup=again, parse_mode="HTML")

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
# ✏️ Редактирование слов
# ═══════════════════════════════════════════════
@router.message(F.text == "✏️ Редактировать")
async def edit_words_start(message: Message, state: FSMContext, vocab_service: FromDishka[VocabularyService]):
    """Список слов с возможностью правки (перевод/слово/контекст)."""
    await state.clear()
    words = await vocab_service.get_all_words(message.from_user.id, limit=50)
    if not words:
        await message.answer(
            "📭 <b>Словарь пуст</b>\n\nНажми <b>➕ Добавить слово</b>, чтобы начать!",
            reply_markup=vocab_menu(),
            parse_mode="HTML",
        )
        return
    text, kb = _edit_list_text_and_kb(words)
    await message.answer(text, reply_markup=kb, parse_mode="HTML")


@router.callback_query(F.data == "vocab:edit_list")
async def edit_words_list_cb(callback: CallbackQuery, vocab_service: FromDishka[VocabularyService]):
    words = await vocab_service.get_all_words(callback.from_user.id, limit=50)
    if not words:
        await callback.message.edit_text("📭 <b>Словарь пуст</b>", parse_mode="HTML")
        await callback.answer()
        return
    text, kb = _edit_list_text_and_kb(words)
    try:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("vocab:edit:"))
async def open_word_editor(callback: CallbackQuery, vocab_service: FromDishka[VocabularyService]):
    """Карточка слова с кнопками редактирования полей."""
    raw = callback.data.split(":")[2]
    if not raw.isdigit():
        await callback.answer()
        return
    word = await vocab_service.get_word(int(raw), callback.from_user.id)
    if word is None:
        await callback.answer("❌ Слово не найдено", show_alert=True)
        return
    text, kb = _word_card(word)
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("vocab:edf:"))
async def choose_field_to_edit(
    callback: CallbackQuery, state: FSMContext, vocab_service: FromDishka[VocabularyService]
):
    """Запрос нового значения выбранного поля."""
    parts = callback.data.split(":")
    if len(parts) != 4 or parts[2] not in _EDIT_FIELDS or not parts[3].isdigit():
        await callback.answer()
        return
    field, word_id = parts[2], int(parts[3])
    word = await vocab_service.get_word(word_id, callback.from_user.id)
    if word is None:
        await callback.answer("❌ Слово не найдено", show_alert=True)
        return
    await state.set_state(EditWordFSM.editing)
    await state.update_data(word_id=word_id, field=field)
    if field == "context":
        prompt = "📝 Введи новый <b>контекст</b> (или <b>⏭ Пропустить</b> — очистить):"
        kb = edit_word_keyboard(allow_skip=True)
    else:
        prompt = f"✏️ Введи новый <b>{_EDIT_FIELDS[field]}</b>:"
        kb = edit_word_keyboard()
    await callback.message.answer(prompt, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@router.message(EditWordFSM.editing, F.text.not_in(NAV_BUTTONS))
async def save_edited_field(message: Message, state: FSMContext, vocab_service: FromDishka[VocabularyService]):
    data = await state.get_data()
    word_id = data.get("word_id")
    field = data.get("field")
    if not word_id or field not in _EDIT_FIELDS:
        await state.clear()
        await message.answer("Начни заново: «🧠 Словарь» → «✏️ Редактировать».", reply_markup=vocab_menu())
        return

    value = message.text.strip()
    await state.clear()

    if field == "word":
        updated = await vocab_service.update_word(word_id, message.from_user.id, word=value or "—")
    elif field == "translation":
        updated = await vocab_service.update_word(word_id, message.from_user.id, translation=value)
    else:  # context
        context = None if value == "⏭ Пропустить" else value
        updated = await vocab_service.update_word(
            word_id, message.from_user.id, set_context=True, context=context
        )

    if updated is None:
        await message.answer("❌ Слово не найдено.", reply_markup=vocab_menu())
        return

    await message.answer("✅ <b>Сохранено</b>", reply_markup=vocab_menu(), parse_mode="HTML")
    text, kb = _word_card(updated)
    await message.answer(text, reply_markup=kb, parse_mode="HTML")


@router.callback_query(F.data.startswith("vocab:del:"))
async def confirm_delete_word(callback: CallbackQuery, vocab_service: FromDishka[VocabularyService]):
    raw = callback.data.split(":")[2]
    if not raw.isdigit():
        await callback.answer()
        return
    word = await vocab_service.get_word(int(raw), callback.from_user.id)
    if word is None:
        await callback.answer("❌ Слово не найдено", show_alert=True)
        return
    text = (
        "🗑 <b>Удалить слово?</b>\n\n"
        f"🇬🇧 <b>{html_escape(word.word, quote=False)}</b> — {html_escape(word.translation, quote=False)}\n\n"
        "<i>Это действие нельзя отменить.</i>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🗑 Да, удалить", callback_data=f"vocab:delyes:{word.id}")],
        [InlineKeyboardButton(text="⬅️ Отмена", callback_data=f"vocab:edit:{word.id}")],
    ])
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("vocab:delyes:"))
async def do_delete_word(callback: CallbackQuery, vocab_service: FromDishka[VocabularyService]):
    raw = callback.data.split(":")[2]
    if not raw.isdigit():
        await callback.answer()
        return
    ok = await vocab_service.delete_word(int(raw), callback.from_user.id)
    if not ok:
        await callback.answer("❌ Слово не найдено", show_alert=True)
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✏️ К списку", callback_data="vocab:edit_list")],
    ])
    await callback.message.edit_text("🗑 <b>Слово удалено.</b>", reply_markup=kb, parse_mode="HTML")
    await callback.answer("Удалено")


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
