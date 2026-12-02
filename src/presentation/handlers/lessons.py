import json

from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from dishka.integrations.aiogram import FromDishka

from src.application.services import LessonService, UserService, AssessmentService, AdaptiveLearningService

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


def _lessons_text_and_keyboard(lessons):
    text = "📚 <b>Выбери урок:</b>\n\n"
    for i, lesson in enumerate(lessons, 1):
        text += f"{i}. <b>{lesson.title}</b> — {lesson.level}\n"

    buttons = [
        [InlineKeyboardButton(text=f"▶️ {lesson.title}", callback_data=f"lesson:{lesson.id}")]
        for lesson in lessons
    ]
    return text, InlineKeyboardMarkup(inline_keyboard=buttons)


# ═══════════════════════════════════════════════
# Список уроков
# ═══════════════════════════════════════════════
@router.message(F.text == "📚 Уроки")
async def show_lessons(
    message: Message,
    assessment_service: FromDishka[AssessmentService],
    adaptive_service: FromDishka[AdaptiveLearningService],
) -> None:
    """Показывает уроки рядом с уровнем ученика."""
    profile = await assessment_service.get_profile(message.from_user.id)
    lessons = await adaptive_service.recommend_lessons(message.from_user.id, limit=5)
    if not lessons:
        lessons = await assessment_service.recommended_lessons(message.from_user.id)

    if not lessons:
        await message.answer(
            "📭 <b>Пока нет доступных уроков.</b>\n\n"
            "Загляни позже — мы добавляем новые материалы каждую неделю!",
            parse_mode="HTML",
        )
        return

    text, keyboard = _lessons_text_and_keyboard(lessons)
    if profile:
        text = f"🎯 <b>Подобрано под уровень {profile.cefr_level}</b>\n\n" + text
    await message.answer(text, reply_markup=keyboard, parse_mode="HTML")


# ═══════════════════════════════════════════════
# Детальный просмотр урока
# ═══════════════════════════════════════════════
@router.callback_query(F.data.startswith("lesson:"))
async def show_lesson_detail(
    callback: CallbackQuery,
    lesson_service: FromDishka[LessonService],
) -> None:
    """Показывает содержимое урока."""
    lesson_id = int(callback.data.split(":")[1])
    lesson = await lesson_service.get_lesson(lesson_id)

    if not lesson:
        await callback.answer("❌ Урок не найден", show_alert=True)
        return

    text = (
        f"📖 <b>{lesson.title}</b>\n"
        f"🏷 Уровень: {lesson.level}\n"
        f"📂 Категория: {lesson.category}\n\n"
        f"{lesson.content}"
    )

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📝 Пройти тест", callback_data=f"test:{lesson.id}")],
            [InlineKeyboardButton(text="🔙 Назад к урокам", callback_data="back:lessons")],
        ]
    )

    await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data == "back:lessons")
async def back_to_lessons(
    callback: CallbackQuery,
    lesson_service: FromDishka[LessonService],
) -> None:
    """Возвращает к списку уроков."""
    lessons = await lesson_service.get_all_lessons()
    if not lessons:
        await callback.message.delete()
        await callback.answer("Уроков пока нет")
        return

    text, keyboard = _lessons_text_and_keyboard(lessons)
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
) -> None:
    """Начинает тест по уроку."""
    lesson_id = int(callback.data.split(":")[1])
    tests = await lesson_service.get_tests(lesson_id)

    if not tests:
        await callback.answer("😕 Для этого урока пока нет тестов", show_alert=True)
        return

    await state.set_state(TestFSM.taking_test)
    await state.update_data(
        lesson_id=lesson_id,
        tests=tests,
        current=0,
        score=0,
        total=len(tests),
    )
    await callback.answer("📝 Тест начался!")
    await _send_question(callback.message, state)


async def _send_question(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    tests = data["tests"]
    current = data["current"]
    total = data["total"]

    test = tests[current]
    options = _parse_options(test.options)

    text = (
        f"📝 <b>Вопрос {current + 1}/{total}</b>\n\n"
        f"{test.question}"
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
    options = _parse_options(test.options)
    correct = test.correct

    is_correct = (selected == correct)
    await adaptive_service.record_answer(callback.from_user.id, test.lesson_id, is_correct)
    if is_correct:
        score += 1

    result_text = (
        f"{'✅ <b>Верно!</b>' if is_correct else '❌ <b>Неправильно</b>'}\n"
        f"Правильный ответ: <b>{options[correct]}</b>"
    )
    if getattr(test, "explanation", None):
        result_text += f"\n\n💡 {test.explanation}"

    await callback.message.edit_text(result_text, parse_mode="HTML")
    await callback.answer()

    if not is_correct:
        await user_service.record_mistake(
            user_id=callback.from_user.id,
            question=test.question,
            user_answer=options[selected] if 0 <= selected < len(options) else str(selected),
            correct_answer=options[correct],
            explanation=getattr(test, "explanation", None),
            lesson_title=None,
        )

    current += 1
    await state.update_data(current=current, score=score)

    if current >= total:
        await _finish_test(callback.message, state, callback.from_user.id, lesson_service, user_service)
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