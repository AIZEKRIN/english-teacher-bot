from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from dishka.integrations.aiogram import FromDishka

from src.application.assessment_bank import questions_for_difficulty
from src.application.services.assessment_service import AssessmentService
from src.presentation.keyboards import main_menu

router = Router(name="assessment")
QUESTIONS_COUNT = 12


class AssessmentFSM(StatesGroup):
    taking = State()


def _start_keyboard(has_profile: bool = False) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(
        text="🔄 Пройти диагностику заново" if has_profile else "🧭 Определить мой уровень",
        callback_data="assessment:retake" if has_profile else "assessment:start",
    )]]
    if not has_profile:
        rows.append([InlineKeyboardButton(text="⏭ Пропустить пока", callback_data="assessment:skip")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _question_keyboard(question: dict, step: int) -> InlineKeyboardMarkup:
    # step зашит в callback_data для защиты от двойного клика (антидубль).
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=str(option), callback_data=f"assessment:answer:{step}:{i}")]
        for i, option in enumerate(question["options"])
    ])


async def offer_assessment(message: Message) -> None:
    await message.answer(
        "🧭 <b>Сначала определим твой уровень</b>\n\n"
        "Я дам тебе короткий адаптивный тест: если отвечаешь уверенно — задания становятся сложнее; "
        "если сложно — проще. Это займёт около 3–5 минут.\n\n"
        "После теста я подберу стартовый уровень и не буду заставлять тебя проходить то, что ты уже знаешь.",
        reply_markup=_start_keyboard(),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "assessment:start")
async def start_assessment(callback: CallbackQuery, state: FSMContext, assessment_service: FromDishka[AssessmentService]):
    profile = await assessment_service.get_profile(callback.from_user.id)
    if profile:
        await callback.answer("Уровень уже определён")
        await callback.message.answer(
            f"🎯 Твой текущий стартовый уровень: <b>{profile.cefr_level}</b>.\n"
            "Он будет уточняться по твоим реальным ответам.", parse_mode="HTML", reply_markup=main_menu()
        )
        return

    await state.set_state(AssessmentFSM.taking)
    await state.update_data(answers=[], used_ids=[], difficulty=2, current=0)
    await callback.answer("Начинаем диагностику")
    await _send_question(callback.message, state)


@router.callback_query(F.data == "assessment:retake")
async def retake_assessment(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AssessmentFSM.taking)
    await state.update_data(answers=[], used_ids=[], difficulty=2, current=0)
    await callback.answer("Повторяем диагностику")
    await callback.message.answer(
        "🔄 <b>Новая диагностика</b>\n\n"
        "Старый результат будет заменён новым. Отвечай как есть — угадывать не нужно.",
        parse_mode="HTML",
    )
    await _send_question(callback.message, state)


@router.callback_query(F.data == "assessment:skip")
async def skip_assessment(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.answer()
    await callback.message.answer(
        "Окей. Я начну с A2 и буду подстраивать сложность по твоим ответам.\n\n"
        "Когда захочешь точнее определить уровень, нажми /level.",
        reply_markup=main_menu(),
    )


@router.message(F.text == "🧭 Мой уровень")
async def level_menu(message: Message, state: FSMContext, assessment_service: FromDishka[AssessmentService]):
    await state.clear()
    profile = await assessment_service.get_profile(message.from_user.id)
    if profile:
        await message.answer(
            f"🧭 <b>Твоя траектория</b>\n\n🎯 Уровень: <b>{profile.cefr_level}</b>\n"
            f"📊 Диагностика: {profile.score}/{profile.total}\n"
            "\nЯ буду давать задания около твоей текущей границы знаний: знакомое — быстро, сложное — чаще. "
            "Если долго отвечаешь правильно, сложность будет расти.",
            parse_mode="HTML",
            reply_markup=_start_keyboard(has_profile=True),
        )
    else:
        await offer_assessment(message)


@router.message(F.text == "/level")
async def level_command(message: Message, state: FSMContext, assessment_service: FromDishka[AssessmentService]):
    await state.clear()
    profile = await assessment_service.get_profile(message.from_user.id)
    if profile:
        await message.answer(
            f"🎯 <b>Текущий уровень: {profile.cefr_level}</b>\n"
            f"Точность диагностики: {profile.score}/{profile.total}\n"
            "Уровень является предварительной оценкой и уточняется по обучению.",
            parse_mode="HTML",
        )
    else:
        await offer_assessment(message)


async def _send_question(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    difficulty = int(data.get("difficulty", 2))
    used_ids = set(data.get("used_ids", []))
    candidates = questions_for_difficulty(difficulty, used_ids)
    if not candidates:
        await state.clear()
        await message.answer("Не удалось подобрать следующий вопрос. Попробуй /level ещё раз.")
        return
    question = candidates[0]
    await state.update_data(current_question=question, used_ids=list(used_ids | {question["id"]}))
    current = int(data.get("current", 0)) + 1
    await message.answer(
        f"🧭 <b>Диагностика · {current}/{QUESTIONS_COUNT}</b>\n"
        f"Сложность: <b>{question['difficulty']}/6</b>\n\n{question['question']}",
        reply_markup=_question_keyboard(question, int(data.get("current", 0))),
        parse_mode="HTML",
    )


@router.callback_query(AssessmentFSM.taking, F.data.startswith("assessment:answer:"))
async def answer_assessment(callback: CallbackQuery, state: FSMContext, assessment_service: FromDishka[AssessmentService]):
    data = await state.get_data()
    question = data.get("current_question")
    if not question:
        await callback.answer("Диагностика уже завершена", show_alert=True)
        return
    # Антидубль: принимаем ответ только на текущий шаг диагностики.
    # Повторный клик по старому сообщению молча игнорируется.
    parts = callback.data.rsplit(":", 2)
    if len(parts) != 3 or not parts[1].isdigit() or not parts[2].isdigit():
        await callback.answer()
        return
    step, selected = int(parts[1]), int(parts[2])
    if step != int(data.get("current", 0)):
        await callback.answer()
        return
    correct = selected == question["correct"]
    answers = list(data.get("answers", []))
    answers.append({"difficulty": question["difficulty"], "skill": question["skill"], "correct": correct})
    current = int(data.get("current", 0)) + 1
    difficulty = int(data.get("difficulty", 2))
    difficulty = min(6, difficulty + 1) if correct else max(1, difficulty - 1)
    await callback.answer("✅ Верно" if correct else "❌ Не совсем")

    if current >= QUESTIONS_COUNT:
        result = AssessmentService.estimate_result(answers)
        await assessment_service.save_result(callback.from_user.id, result)
        await state.clear()
        skill_text = " · ".join(f"{k}: {v}%" for k, v in result.skill_scores.items())
        await callback.message.edit_text(
            f"🏁 <b>Диагностика завершена</b>\n\n"
            f"🎯 Предварительный уровень: <b>{result.level}</b>\n"
            f"📊 Результат: <b>{result.score}/{result.total}</b>\n"
            f"📚 Навыки: {skill_text}\n\n"
            "Теперь я буду ориентироваться на этот уровень и постепенно повышать сложность. "
            "Это не официальный экзамен CEFR — точность будет улучшаться по мере обучения.",
            parse_mode="HTML",
        )
        await callback.message.answer("Готово. Погнали учиться 🚀", reply_markup=main_menu())
        # Онбординг: тест пройден → открываем игры, ведём к первому уроку.
        try:
            from src.application.services import onboarding_service as ob
            uow = assessment_service._uow
            await ob.set_stage(uow, callback.from_user.id, ob.STAGE_TESTED)
            await callback.message.answer(
                "🎮 <b>Открыты игры!</b> Дуэли, квиз, песни и Escape Room уже в меню.\n\n"
                "📚 Твой первый шаг — урок под твой уровень. Нажми «📚 Уроки»!",
                reply_markup=main_menu(ob.STAGE_TESTED),
                parse_mode="HTML",
            )
        except Exception:
            pass
        return

    await state.update_data(answers=answers, current=current, difficulty=difficulty)
    try:
        await callback.message.edit_text(
            ("✅ <b>Верно!</b>" if correct else "❌ <b>Есть ошибка.</b>") + "\n\nСледующий вопрос →",
            parse_mode="HTML",
        )
    except Exception:
        pass
    await _send_question(callback.message, state)
