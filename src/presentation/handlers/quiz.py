"""Квиз «Кто ты из грамматики?» — тест-персоналити."""
from collections import Counter

from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from src.presentation.keyboards import main_menu
from dishka.integrations.aiogram import FromDishka
from src.application.services.user_service import UserService

router = Router(name="quiz")

QUIZ = [
    {
        "question": "Как ты проводишь выходные?",
        "options": [
            ("Планирую заранее, расписание по часам", "present_simple"),
            ("Живу моментом, что будет — то будет", "present_continuous"),
            ("Вспоминаю, как было круто раньше", "past_simple"),
            ("Мечтаю о будущем", "future_simple"),
        ],
    },
    {
        "question": "Твой друг опаздывает. Что делаешь?",
        "options": [
            ("Звоню каждые 5 минут: Где ты?!", "present_continuous"),
            ("Жду спокойно, он всегда опаздывает", "present_simple"),
            ("Вспоминаю, что сам вчера опоздал", "past_simple"),
            ("Думаю, как избежать этого в будущем", "future_perfect"),
        ],
    },
    {
        "question": "Какой ты в команде?",
        "options": [
            ("Лидер, всегда начинаю первым", "present_simple"),
            ("Поддержка, помогаю всем", "present_continuous"),
            ("Аналитик, изучаю прошлые ошибки", "past_perfect"),
            ("Визионер, вижу конечный результат", "future_simple"),
        ],
    },
    {
        "question": "Твой идеальный вечер?",
        "options": [
            ("Рутина: ужин, сериал, сон в 22:00", "present_simple"),
            ("Спонтанность: куда глаза глядят", "present_continuous"),
            ("Вечер воспоминаний с друзьями", "past_simple"),
            ("Планирование завтрашнего дня", "future_simple"),
        ],
    },
    {
        "question": "Что тебя бесит?",
        "options": [
            ("Когда нарушают мой распорядок", "present_simple"),
            ("Когда меня тормозят", "present_continuous"),
            ("Когда забывают прошлые уроки", "past_perfect"),
            ("Когда нет плана на будущее", "future_perfect"),
        ],
    },
]

RESULTS = {
    "present_simple": {
        "name": "Present Simple Петр",
        "desc": "Ты человек рутины и привычек! Надёжный, предсказуемый, с тебя пример.",
        "emoji": "📅",
    },
    "present_continuous": {
        "name": "Present Continuous Челси",
        "desc": "Ты всегда в движении! Живёшь здесь и сейчас, энергия бьёт ключом.",
        "emoji": "⚡",
    },
    "past_simple": {
        "name": "Past Simple Патрик",
        "desc": "Ты романтик, который живёт воспоминаниями. Старая школа — твоя школа.",
        "emoji": "📸",
    },
    "future_simple": {
        "name": "Future Simple Фиона",
        "desc": "Ты мечтатель и визионер! Всегда смотришь вперёд, мир у твоих ног.",
        "emoji": "🔮",
    },
    "past_perfect": {
        "name": "Past Perfect Пол",
        "desc": "Ты аналитик и мудрец! Всё просчитал ещё до того, как случилось.",
        "emoji": "🧠",
    },
    "future_perfect": {
        "name": "Future Perfect Фред",
        "desc": "Ты стратег! Когда все суетятся, у тебя уже готов план Б.",
        "emoji": "🎯",
    },
}


class QuizFSM(StatesGroup):
    taking = State()


# ═══════════════════════════════════════════════
# Старт
# ═══════════════════════════════════════════════
@router.message(F.text == "🧩 Грамматика-квиз")
async def quiz_start(message: Message, state: FSMContext):
    await state.set_state(QuizFSM.taking)
    await state.update_data(q_num=0, answers=[])
    await message.answer(
        "🧩 <b>Кто ты из грамматики?</b>\n\n"
        "5 вопросов о твоём характере. В конце узнаешь, "
        "какое английское время тебе ближе всего! ✨",
        parse_mode="HTML",
    )
    await _send_question(message, 0)


async def _send_question(message: Message, q_num: int) -> None:
    q = QUIZ[q_num]
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=opt[0], callback_data=f"qopt:{i}")]
            for i, opt in enumerate(q["options"])
        ]
    )
    await message.answer(
        f"<b>Вопрос {q_num + 1}/{len(QUIZ)}</b>\n\n{q['question']}",
        reply_markup=kb,
        parse_mode="HTML",
    )


# ═══════════════════════════════════════════════
# Ответы
# ═══════════════════════════════════════════════
@router.callback_query(QuizFSM.taking, F.data.startswith("qopt:"))
async def quiz_answer(callback: CallbackQuery, state: FSMContext, user_service: FromDishka[UserService]):
    opt_idx = int(callback.data.split(":")[1])
    data = await state.get_data()
    q_num = data["q_num"]
    answers = data["answers"]

    grammar_type = QUIZ[q_num]["options"][opt_idx][1]
    answers.append(grammar_type)
    q_num += 1
    await callback.answer()

    if q_num >= len(QUIZ):
        await _finish(callback, answers, state, user_service)
        return

    await state.update_data(q_num=q_num, answers=answers)
    await _send_question(callback.message, q_num)


async def _finish(callback: CallbackQuery, answers: list, state: FSMContext, user_service: UserService):
    await state.clear()
    from src.application.services import antifarm_service

    xp = 20  # честная награда: столько же обещает подсказка в профиле (_xp_tip)
    uow = user_service._uow
    if await antifarm_service.can_award(uow, callback.from_user.id, "quiz"):
        await user_service.award_xp(callback.from_user.id, xp)
        await antifarm_service.mark_awarded(uow, callback.from_user.id, "quiz")
        xp_line = f"⭐ +{xp} XP"
    else:
        xp_line = "⏳ XP за квиз уже получен сегодня — играй для удовольствия! Награда обновится через несколько часов."
    result_type = Counter(answers).most_common(1)[0][0]
    result = RESULTS.get(result_type, RESULTS["present_simple"])

    await callback.message.answer(
        f"🎉 <b>Результат готов!</b>\n\n"
        f"{result['emoji']} <b>Ты — {result['name']}!</b>\n\n"
        f"{result['desc']}\n\n{xp_line}",
        reply_markup=main_menu(),
        parse_mode="HTML",
    )
    await callback.answer()
