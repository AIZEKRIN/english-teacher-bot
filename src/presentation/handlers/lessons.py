import json
from html import escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from dishka.integrations.aiogram import FromDishka

from src.application.services import (
    AdaptiveLearningService,
    AssessmentService,
    LessonService,
    UserService,
)
from src.application.services.lesson_ai import explain_mistake
from src.application.services.lesson_content_service import LessonContentService
from src.infrastructure.ai.ai_client import AIClient

router = Router(name="lessons")


class TestFSM(StatesGroup):
    taking_test = State()


def _parse_options(options) -> list:
    """Парсит варианты ответов: список или JSON-строка."""
    if isinstance(options, list):
        return options
    try:
        return json.loads(options)
    except (TypeError, ValueError):
        return [str(options)]


LESSON_TITLE_RU: dict[str, str] = {
    "Greetings & introductions": "Приветствия и знакомство",
    "To be: questions and negatives": "Глагол to be: вопросы и отрицания",
    "There is / there are": "Конструкция there is / there are",
    "Present Simple routines": "Present Simple: привычки и рутина",
    "Food and ordering": "Еда и заказ в кафе",
    "Past Simple stories": "Past Simple: рассказы о прошлом",
    "Comparatives": "Степени сравнения прилагательных",
    "Future plans": "Планы на будущее (going to / will)",
    "Travel English": "Английский в путешествии",
    "Present Perfect basics": "Основы Present Perfect",
    "Work and careers": "Работа и карьера",
    "Conditionals zero and first": "Условные предложения (0 и 1 тип)",
    "Listening for gist": "Аудирование: понимание основной мысли",
    "Reported speech": "Косвенная речь",
    "Passive voice": "Пассивный залог",
    "Phrasal verbs at work": "Фразовые глаголы в работе",
    "Argumentation and opinion": "Аргументация и выражение мнения",
    "Listening for detail": "Аудирование: детали",
    "Inversion for emphasis": "Инверсия для эмфазы",
    "Collocations and precision": "Коллокации и точность речи",
    "Negotiation language": "Язык переговоров",
    "Academic argument": "Академическая аргументация",
    "Register and style": "Регистр и стиль",
    "Nuance and implication": "Нюансы и подтекст",
}


def _norm_title(title: str) -> str:
    """Нормализация названия: регистр и лишние пробелы не влияют на поиск перевода."""
    return " ".join(str(title).strip().casefold().split())


_LESSON_TITLE_RU_NORM: dict[str, str] = {_norm_title(k): v for k, v in LESSON_TITLE_RU.items()}


def _lesson_hint(lesson) -> str:
    """Русский перевод названия урока — подсказка при выборе."""
    return _LESSON_TITLE_RU_NORM.get(_norm_title(getattr(lesson, "title", "")), "")


def _lessons_text_and_keyboard(lessons):
    text = "📚 <b>Выбери урок:</b>\n\n"
    for i, lesson in enumerate(lessons, 1):
        text += f"{i}. <b>{lesson.title}</b> — <code>{lesson.level}</code>\n"
        hint = _lesson_hint(lesson)
        if hint:
            text += f"   🇷🇺 <i>{hint}</i>\n"

    buttons = [
        [InlineKeyboardButton(
            text=f"▶️ {lesson.title}",
            callback_data=f"lesson:{lesson.id}",
        )]
        for lesson in lessons
    ]
    return text, InlineKeyboardMarkup(inline_keyboard=buttons)


# ═══════════════════════════════════════════════
# Список уроков (с учётом уровня: никогда выше)
# ═══════════════════════════════════════════════
CEFR_ORDER = ("A1", "A2", "B1", "B2", "C1", "C2")


def _level_idx(level: str) -> int:
    """Индекс уровня CEFR (неизвестный/пустой → A2)."""
    return CEFR_ORDER.index(level) if level in CEFR_ORDER else CEFR_ORDER.index("A2")


async def _pick_lessons_for_user(user_id, assessment_service, adaptive_service, limit: int = 5):
    """Уроки не выше уровня ученика: сначала его уровень, затем ниже.

    Жёстко отсекаем уроки выше уровня — независимо от алгоритма рекомендаций.
    """
    profile = await assessment_service.get_profile(user_id)
    user_level = profile.cefr_level if profile else "A2"
    max_idx = _level_idx(user_level)

    candidates = await adaptive_service.recommend_lessons(user_id, limit=limit * 3)
    if not candidates:
        candidates = await assessment_service.recommended_lessons(user_id)

    lessons = [l for l in candidates if _level_idx(getattr(l, "level", "A2")) <= max_idx]
    lessons.sort(
        key=lambda l: (abs(_level_idx(getattr(l, "level", "A2")) - max_idx), getattr(l, "order_num", 0))
    )
    return profile, user_level, lessons[:limit]


@router.message(F.text == "📚 Уроки")
async def show_lessons(
    message: Message,
    assessment_service: FromDishka[AssessmentService],
    adaptive_service: FromDishka[AdaptiveLearningService],
) -> None:
    """Показывает уроки уровня ученика и ниже (никогда выше)."""
    _profile, user_level, lessons = await _pick_lessons_for_user(
        message.from_user.id, assessment_service, adaptive_service
    )

    if not lessons:
        await message.answer(
            f"📭 <b>Уроков уровня ≤ {user_level} пока нет.</b>\n\n"
            "Пройди диагностику 🧭 — подберём точнее, или загляни позже.",
            parse_mode="HTML",
        )
        return

    text, keyboard = _lessons_text_and_keyboard(lessons)
    text = f"🎯 <b>Подобрано под уровень {user_level}</b>\n\n" + text
    await message.answer(text, reply_markup=keyboard, parse_mode="HTML")


# ═══════════════════════════════════════════════
# Детальный просмотр урока
# ═══════════════════════════════════════════════
@router.callback_query(F.data.startswith("lesson:"))
async def show_lesson_detail(
    callback: CallbackQuery,
    lesson_service: FromDishka[LessonService],
    content_service: FromDishka[LessonContentService],
) -> None:
    """Показывает содержимое урока (AI-материал генерируется при первом открытии)."""
    lesson_id = int(callback.data.split(":")[1])
    lesson = await lesson_service.get_lesson(lesson_id)

    if not lesson:
        await callback.answer("❌ Урок не найден", show_alert=True)
        return

    await callback.answer()
    # Первый просмотр: генерим полный материал (кэшируется в БД для всех).
    if not lesson.full_content:
        await callback.message.edit_text(
            f"📖 <b>{escape(lesson.title)}</b>\n\n⏳ Готовлю подробный материал урока (~20 сек)...",
            parse_mode="HTML",
        )
        try:
            await content_service.ensure_content(lesson_id)
            lesson = await lesson_service.get_lesson(lesson_id)
        except Exception:
            pass  # покажем короткий контент ниже

    body = lesson.full_content or lesson.content
    text = (
        f"📖 <b>{escape(lesson.title)}</b>\n"
        f"🏷 Уровень: {lesson.level}\n\n"
        f"{escape(body)}"
    )
    # Telegram-лимит 4096: длинные уроки режем на части.
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📝 Пройти тест", callback_data=f"test:{lesson.id}")],
            [InlineKeyboardButton(text="🔙 Назад к урокам", callback_data="back:lessons")],
        ]
    )
    if len(text) <= 4000:
        await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    else:
        await callback.message.edit_text(
            f"📖 <b>{escape(lesson.title)}</b> — 🏷 {lesson.level}\n\nМатериал урока 👇",
            parse_mode="HTML",
        )
        chunks = [body[i:i + 3800] for i in range(0, len(body), 3800)]
        for chunk in chunks[:-1]:
            await callback.message.answer(escape(chunk), parse_mode="HTML")
        await callback.message.answer(escape(chunks[-1]), reply_markup=keyboard, parse_mode="HTML")


@router.callback_query(F.data == "back:lessons")
async def back_to_lessons(
    callback: CallbackQuery,
    assessment_service: FromDishka[AssessmentService],
    adaptive_service: FromDishka[AdaptiveLearningService],
) -> None:
    """Возвращает к списку уроков (тоже с учётом уровня)."""
    _profile, user_level, lessons = await _pick_lessons_for_user(
        callback.from_user.id, assessment_service, adaptive_service
    )
    if not lessons:
        await callback.message.delete()
        await callback.answer(f"Уроков уровня ≤ {user_level} пока нет")
        return

    text, keyboard = _lessons_text_and_keyboard(lessons)
    text = f"🎯 <b>Подобрано под уровень {user_level}</b>\n\n" + text
    await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    await callback.answer()


# ═══════════════════════════════════════════════
# ТЕСТ (FSM)
# ═══════════════════════════════════════════════
@router.callback_query(F.data.startswith("test:"))
async def start_test(
    callback: CallbackQuery,
    state: FSMContext,
    lesson_service: FromDishka[LessonService],
    content_service: FromDishka[LessonContentService],
    adaptive_service: FromDishka[AdaptiveLearningService],
) -> None:
    """Начинает тест: 5 случайных вопросов из банка, сложность по mastery."""
    lesson_id = int(callback.data.split(":")[1])

    # Банк мог ещё не сгенериться (юзер пропустил материал) — гарантируем.
    try:
        await content_service.ensure_content(lesson_id)
    except Exception:
        pass

    mastery = None
    try:
        points = await adaptive_service.get_map(callback.from_user.id)
        lesson = await lesson_service.get_lesson(lesson_id)
        for p in points:
            if lesson and p.title == lesson.title:
                mastery = p.mastery
                break
    except Exception:
        pass

    tests = await content_service.pick_test_questions(lesson_id, mastery=mastery)
    if not tests:
        await callback.answer("😕 Для этого урока пока нет тестов", show_alert=True)
        return

    await state.set_state(TestFSM.taking_test)
    # pick_test_questions уже возвращает plain-dict снапшоты (варианты ответов
    # перемешаны) — их и кладём в FSM. Повторная переупаковка из ORM-объектов
    # здесь падала с 'dict' object has no attribute 'id', а ORM-объекты после
    # JSON-сериализации persistent-хранилища превращались бы в строки.
    tests_data = list(tests)
    await state.update_data(
        lesson_id=lesson_id,
        tests=tests_data,
        current=0,
        score=0,
        total=len(tests_data),
    )
    await callback.answer("📝 Тест начался!")
    await _send_question(callback.message, state)


async def _send_question(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    tests = data["tests"]
    current = data["current"]
    total = data["total"]

    test = tests[current]
    options = _parse_options(test["options"])

    text = (
        f"📝 <b>Вопрос {current + 1}/{total}</b>\n\n"
        f"{test['question']}"
    )

    buttons = [
        [InlineKeyboardButton(text=str(opt), callback_data=f"answer:{current}:{i}")]
        for i, opt in enumerate(options)
    ]
    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

    await message.answer(text, reply_markup=keyboard, parse_mode="HTML")


@router.callback_query(TestFSM.taking_test, F.data.startswith("answer:"))
async def process_answer(
    callback: CallbackQuery,
    state: FSMContext,
    lesson_service: FromDishka[LessonService],
    user_service: FromDishka[UserService],
    adaptive_service: FromDishka[AdaptiveLearningService],
    ai_client: FromDishka[AIClient],
) -> None:
    """Обрабатывает ответ на вопрос теста."""
    # Антидубль: в callback_data зашит номер вопроса. Повторный клик по
    # старому сообщению (или двойной клик) игнорируется без начисления XP.
    parts = callback.data.split(":")
    if len(parts) != 3 or not parts[1].isdigit() or not parts[2].isdigit():
        await callback.answer()
        return

    data = await state.get_data()
    tests = data["tests"]
    current = data["current"]
    score = data["score"]
    total = data["total"]

    q_num, selected = int(parts[1]), int(parts[2])
    if q_num != current:
        await callback.answer()
        return

    test = tests[current]
    options = _parse_options(test["options"])
    correct = test["correct"]

    is_correct = (selected == correct)
    await adaptive_service.record_answer(callback.from_user.id, test["lesson_id"], is_correct)
    if is_correct:
        score += 1

    result_text = (
        f"{'✅ <b>Верно!</b>' if is_correct else '❌ <b>Неправильно</b>'}\n"
        f"Правильный ответ: <b>{options[correct]}</b>"
    )
    if test.get("explanation"):
        result_text += f"\n\n💡 {test['explanation']}"

    await callback.message.edit_text(result_text, parse_mode="HTML")
    await callback.answer()

    if not is_correct:
        await user_service.record_mistake(
            user_id=callback.from_user.id,
            question=test["question"],
            user_answer=options[selected] if 0 <= selected < len(options) else str(selected),
            correct_answer=options[correct],
            explanation=test.get("explanation"),
            lesson_title=None,
        )
        # AI-разбор ошибки на русском: почему неверно и какое правило работает.
        try:
            lesson = await lesson_service.get_lesson(test["lesson_id"])
            explanation = await explain_mistake(
                ai_client,
                topic=lesson.title if lesson else "английская грамматика",
                level=lesson.level if lesson else "A2",
                question=test["question"],
                user_answer=options[selected] if 0 <= selected < len(options) else str(selected),
                correct_answer=options[correct],
            )
            await callback.message.answer(
                f"🤖 <b>Разбор ошибки:</b>\n\n{escape(explanation)}", parse_mode="HTML"
            )
        except Exception:
            pass  # разбор — бонус, не должен ломать тест

    current += 1
    await state.update_data(current=current, score=score)

    if current >= total:
        await _finish_test(callback.message, state, callback.from_user.id, lesson_service, user_service)
        # Квест дня «пройди тест урока».
        try:
            from src.application.services.engagement_service import EngagementService
            # uow берём из dishka-контейнера хендлера через lesson_service._uow
            finished = await EngagementService(lesson_service._uow).record_quest_progress(user_id=callback.from_user.id, quest_type="lesson")
            for f in finished:
                await callback.message.answer(f"🎯 <b>Квест выполнен!</b> {escape(f['description'])} — +{f['reward_xp']} XP", parse_mode="HTML")
        except Exception:
            pass
    else:
        await _send_question(callback.message, state)


async def _finish_test(
    message: Message,
    state: FSMContext,
    user_id: int,
    lesson_service: LessonService,
    user_service: UserService,
) -> None:
    data = await state.get_data()
    score = data["score"]
    total = data["total"]
    percentage = round(score / total * 100)

    if percentage == 100:
        emoji = "🏆"
        comment = "Идеально! Ты молодец!"
    elif percentage >= 70:
        emoji = "🎉"
        comment = "Отличный результат!"
    elif percentage >= 50:
        emoji = "💪"
        comment = "Неплохо! Есть куда расти."
    else:
        emoji = "📚"
        comment = "Стоит повторить урок ещё раз."

    await lesson_service.complete_lesson(user_id, data["lesson_id"], score)
    await user_service.add_stats(user_id, score, total)
    if score == total:
        await user_service.unlock_achievement(user_id, "perfect_test")
    xp = 10  # честная награда: столько же обещает подсказка в профиле (_xp_tip)
    xp_result = await user_service.award_xp(user_id, xp)

    await message.answer(
        f"{emoji} <b>Тест завершён!</b>\n\n"
        f"Правильных ответов: <b>{score}/{total}</b> ({percentage}%)\n\n"
        f"{comment}\n\n⭐ +{xp} XP" + (f"\n🎖 Новый ранг: <b>{xp_result.new_rank}</b>" if xp_result and xp_result.rank_changed else ""),
        parse_mode="HTML",
    )
    await state.clear()
    # Онбординг: первый урок → полное меню + поздравление.
    try:
        from src.application.services import onboarding_service as ob
        uow = user_service._uow
        stage = await ob.get_stage(uow, user_id)
        if stage in (ob.STAGE_NEW, ob.STAGE_DEMO, ob.STAGE_TESTED):
            await ob.set_stage(uow, user_id, ob.STAGE_GRADUATE)
            await message.answer(
                "🎓 <b>Первый урок пройден — ты в игре!</b>\n\n"
                "✨ Открыты ВСЕ возможности: турниры, Knowledge Map, Лига Чемпионов.\n"
                "Загляни в «📅 План дня» — там твоя программа на сегодня!",
                reply_markup=__import__("src.presentation.keyboards", fromlist=["main_menu"]).main_menu(ob.STAGE_GRADUATE),
                parse_mode="HTML",
            )
    except Exception:
        pass
