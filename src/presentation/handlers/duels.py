import asyncio
import logging

from aiogram import Bot, Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from dishka.integrations.aiogram import FromDishka

from src.application.services.duel_service import DuelService
from src.application.services.user_service import UserService
from src.application.unit_of_work import UnitOfWork
from src.presentation.keyboards import main_menu, duel_menu

logger = logging.getLogger(__name__)

router = Router(name="duels")

QUESTION_TIME_SECONDS = 15

# Активные таймеры вопросов: {(duel_id, q_num): asyncio.Task}
_timers: dict[tuple[int, int], asyncio.Task] = {}


class DuelFSM(StatesGroup):
    in_duel = State()


# ═══════════════════════════════════════════════
# Таймер вопроса (Шаг D)
# ═══════════════════════════════════════════════
def _cancel_timer(duel_id: int, q_num: int) -> None:
    task = _timers.pop((duel_id, q_num), None)
    if task:
        task.cancel()


def _cancel_duel_timers(duel_id: int) -> None:
    for key in [k for k in list(_timers) if k[0] == duel_id]:
        _timers.pop(key).cancel()


async def _award_duel_xp(session: AsyncSession, result: dict) -> None:
    """Начисление XP за дуэль: победителю 50, проигравшему 10, ничья — по 25."""
    user_service = UserService(UnitOfWork(session))
    winner = result.get("winner_id")
    p1, p2 = result["player1_id"], result["player2_id"]
    if winner:
        loser = p2 if winner == p1 else p1
        await user_service.award_xp(winner, 50)
        await user_service.unlock_achievement(winner, "duel_winner")
        if loser:
            await user_service.award_xp(loser, 10)
    else:
        await user_service.award_xp(p1, 25)
        if p2:
            await user_service.award_xp(p2, 25)


async def _question_timer(
    bot: Bot,
    session_factory: async_sessionmaker[AsyncSession],
    duel_id: int,
    q_num: int,
) -> None:
    """Через 15 секунд проставляет таймауты не ответившим."""
    key = (duel_id, q_num)
    try:
        await asyncio.sleep(QUESTION_TIME_SECONDS)

        async with session_factory() as session:
            service = DuelService(UnitOfWork(session))
            result = await service.apply_timeouts(duel_id, q_num)

        if not result.get("changed"):
            return

        for pid in result["timed_out"]:
            try:
                await bot.send_message(
                    pid,
                    "⏱️ <b>Время вышло!</b>\n\n"
                    f"Правильный ответ: <b>{result['correct_answer']}</b>",
                    parse_mode="HTML",
                )
                logger.info("DUEL: таймаут уведомлён игрок %d", pid)
            except Exception as e:
                logger.warning("DUEL: не удалось уведомить %d: %s", pid, e)

        if result["finished"]:
            async with session_factory() as session:
                await _award_duel_xp(session, result)
            await _announce_results(bot, result)
        else:
            await asyncio.sleep(1)
            async with session_factory() as session:
                service = DuelService(UnitOfWork(session))
                await _send_question(
                    bot, service, duel_id, q_num + 1, session_factory
                )
    finally:
        _timers.pop(key, None)


# ═══════════════════════════════════════════════
# Меню дуэлей
# ═══════════════════════════════════════════════
@router.message(F.text == "🎯 Дуэли")
async def duel_main(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "⚔️ <b>Дуэли</b>\n\n"
        "10 вопросов, одинаковых для обоих игроков. Кто больше правильных ответов — тот победитель!\n\n"
        "⏱️ На каждый вопрос — <b>15 секунд</b>! Не успел — автопропуск.\n\n"
        "• <b>Создать дуэль</b> — жди соперника\n"
        "• <b>Найти дуэль</b> — присоединись к ждущему\n"
        "• <b>Мои дуэли</b> — история",
        reply_markup=duel_menu(),
        parse_mode="HTML",
    )


# ═══════════════════════════════════════════════
# Создание дуэли
# ═══════════════════════════════════════════════
@router.message(F.text == "⚔️ Создать дуэль")
async def create_duel(
    message: Message,
    state: FSMContext,
    duel_service: FromDishka[DuelService],
):
    result = await duel_service.create_duel(message.from_user.id)
    logger.info("DUEL: create_duel для %d -> %s", message.from_user.id, result)

    if "error" in result:
        await message.answer(
            f"😕 {result['error']}",
            reply_markup=duel_menu(),
            parse_mode="HTML",
        )
        return

    await message.answer(
        f"⚔️ <b>Дуэль #{result['duel_id']} создана!</b>\n\n"
        f"Вопросов: {result['total']}\n\n"
        "Как только соперник нажмёт «Найти дуэль» — первый вопрос придёт "
        "автоматически тебе и ему. Можешь позвать друга! 📣",
        reply_markup=duel_menu(),
        parse_mode="HTML",
    )


# ═══════════════════════════════════════════════
# Поиск дуэли
# ═══════════════════════════════════════════════
@router.message(F.text == "🔍 Найти дуэль")
async def find_duel(
    message: Message,
    state: FSMContext,
    duel_service: FromDishka[DuelService],
    session_factory: FromDishka[async_sessionmaker[AsyncSession]],
):
    found = await duel_service.find_waiting_duel(message.from_user.id)
    logger.info("DUEL: find_duel для %d -> %s", message.from_user.id, found)

    if not found:
        await message.answer(
            "🔍 <b>Свободных дуэлей нет</b>\n\n"
            "Создай свою — кто-нибудь присоединится!",
            reply_markup=duel_menu(),
            parse_mode="HTML",
        )
        return

    await state.set_state(DuelFSM.in_duel)
    await state.update_data(duel_id=found["duel_id"])

    # Уведомляем создателя дуэли
    try:
        await message.bot.send_message(
            found["opponent_id"],
            f"⚔️ <b>Соперник найден!</b>\n\n"
            f"Дуэль #{found['duel_id']} начинается. Первый вопрос ниже 👇\n"
            f"⏱️ На каждый вопрос — <b>15 секунд</b>!",
            parse_mode="HTML",
        )
        logger.info("DUEL: создатель %d уведомлён", found["opponent_id"])
    except Exception as e:
        logger.warning("DUEL: не удалось уведомить создателя: %s", e)

    await message.answer(
        f"⚔️ <b>Ты в дуэли #{found['duel_id']}!</b>\n\n"
        "Первый вопрос ниже 👇\n"
        "⏱️ На каждый вопрос — <b>15 секунд</b>!",
        parse_mode="HTML",
    )

    await _send_question(message.bot, duel_service, found["duel_id"], 0, session_factory)


# ═══════════════════════════════════════════════
# Ответы на вопросы (inline-кнопки)
# ═══════════════════════════════════════════════
def _answer_kb(duel_id: int, q_num: int, options: list) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=str(opt), callback_data=f"dans:{duel_id}:{q_num}:{i}")]
            for i, opt in enumerate(options)
        ]
    )


async def _send_question(
    bot: Bot,
    duel_service: DuelService,
    duel_id: int,
    q_num: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    """Отправить вопрос обоим игрокам и запустить таймер 15 сек."""
    duel = await duel_service.get_duel(duel_id)
    logger.info("DUEL: _send_question дуэль #%d, вопрос %d, статус: %s",
                duel_id, q_num, duel["status"] if duel else None)
    if not duel or duel["status"] != "active":
        return

    question = await _get_question_data(duel_service, duel_id, q_num)
    if not question:
        logger.warning("DUEL: вопрос %d для дуэли #%d не найден!", q_num, duel_id)
        return

    text = (
        f"⚔️ <b>Вопрос {q_num + 1}/{duel['total']}</b>  ⏱️ 15 сек!\n\n"
        f"{question['question']}"
    )
    kb = _answer_kb(duel_id, q_num, question["options"])

    sent = False
    for player_id in (duel["player1_id"], duel["player2_id"]):
        if player_id:
            try:
                await bot.send_message(player_id, text, reply_markup=kb, parse_mode="HTML")
                sent = True
                logger.info("DUEL: вопрос отправлен игроку %d", player_id)
            except Exception as e:
                logger.warning("DUEL: не удалось отправить вопрос игроку %d: %s", player_id, e)

    if sent:
        try:
            await duel_service.set_question_deadline(duel_id, q_num, 15)
        except Exception:
            logger.exception("DUEL: не удалось сохранить deadline")
        task = asyncio.create_task(
            _question_timer(bot, session_factory, duel_id, q_num)
        )
        _timers[(duel_id, q_num)] = task


async def _get_question_data(duel_service: DuelService, duel_id: int, q_num: int):
    full = await duel_service.get_duel_full(duel_id)
    if not full or q_num >= len(full["questions"]):
        return None
    return full["questions"][q_num]


@router.callback_query(F.data.startswith("dans:"))
async def process_answer(
    callback: CallbackQuery,
    state: FSMContext,
    duel_service: FromDishka[DuelService],
    user_service: FromDishka[UserService],
    session_factory: FromDishka[async_sessionmaker[AsyncSession]],
):
    _, duel_id, q_num, idx = callback.data.split(":")
    duel_id, q_num, idx = int(duel_id), int(q_num), int(idx)

    result = await duel_service.submit_answer(
        duel_id, callback.from_user.id, q_num, idx
    )

    if "error" in result:
        await callback.answer(result["error"], show_alert=True)
        return

    # Показываем итог ответа
    verdict = "✅ <b>Верно!</b>" if result["correct"] else "❌ <b>Неправильно</b>"
    text = (
        f"{verdict}\n\n"
        f"Правильный ответ: <b>{result['correct_answer']}</b>\n"
        f"Твой счёт: <b>{result['my_score']}</b>"
    )
    if result.get("explanation"):
        text += f"\n\n💡 {result['explanation']}"

    try:
        await callback.message.edit_text(text, parse_mode="HTML")
    except Exception:
        pass
    await callback.answer()

    # Дуэль завершена — итог обоим + XP
    if result["finished"]:
        _cancel_duel_timers(duel_id)
        await state.clear()
        async with session_factory() as session:
            await _award_duel_xp(session, result)
        await _announce_results(callback.bot, result)
        return

    # Оба ответили на текущий вопрос — шлём следующий
    if result["both_answered_current"]:
        _cancel_timer(duel_id, q_num)
        await _send_question(callback.bot, duel_service, duel_id, q_num + 1, session_factory)
    else:
        await callback.message.answer(
            "⏳ <i>Ответ принят. Ждём соперника...</i>",
            parse_mode="HTML",
        )


async def _announce_results(bot: Bot, result: dict):
    p1, p2 = result["player1_id"], result["player2_id"]
    winner = result.get("winner_id")
    p1s, p2s = result["p1_score"], result["p2_score"]

    for uid in (p1, p2):
        if not uid:
            continue
        if winner is None:
            text = (
                "🤝 <b>Ничья!</b>\n\n"
                f"Счёт: {p1s} : {p2s}\n"
                "Оба молодцы! ⭐ +25 XP каждому"
            )
        elif uid == winner:
            text = (
                "🏆 <b>Победа!</b>\n\n"
                f"Счёт: {p1s} : {p2s}\n"
                "Ты сильнее соперника! ⚔️ ⭐ +50 XP"
            )
        else:
            text = (
                "💔 <b>Поражение</b>\n\n"
                f"Счёт: {p1s} : {p2s}\n"
                "Потренируйся и верь в реванш! 💪 ⭐ +10 XP"
            )
        try:
            await bot.send_message(uid, text, parse_mode="HTML")
        except Exception as e:
            logger.warning("DUEL: не удалось отправить итог игроку %d: %s", uid, e)


# ═══════════════════════════════════════════════
# Мои дуэли
# ═══════════════════════════════════════════════
@router.message(F.text == "📋 Мои дуэли")
async def my_duels(
    message: Message,
    state: FSMContext,
    duel_service: FromDishka[DuelService],
):
    await _show_user_duels(message, duel_service, message.from_user.id)


async def _show_user_duels(message: Message, duel_service: DuelService, user_id: int) -> None:
    """Рендерит список дуэлей пользователя.

    user_id передаётся явно: у callback.message отправитель — бот,
    поэтому нельзя полагаться на message.from_user при вызове из callback.
    """
    duels = await duel_service.get_user_duels(user_id)
    logger.info("DUEL: игрок %d запросил дуэли, найдено: %d",
                user_id, len(duels))
    if not duels:
        await message.answer(
            "📋 <b>Твои дуэли</b>\n\n"
            "Пока пусто — сыграй первую!",
            reply_markup=duel_menu(),
            parse_mode="HTML",
        )
        return

    text = "📋 <b>Твои дуэли:</b>\n\n"
    open_buttons = []
    for d in duels:
        if d["status"] == "waiting":
            status = "⏳ Ждёт соперника"
            open_buttons.append(
                InlineKeyboardButton(text=f"🏳 Отменить #{d['duel_id']}", callback_data=f"dend:{d['duel_id']}")
            )
        elif d["status"] == "active":
            status = "🟢 Идёт"
            open_buttons.append(
                InlineKeyboardButton(text=f"🏳 Сдаться #{d['duel_id']}", callback_data=f"dend:{d['duel_id']}")
            )
        elif d["winner_id"] == user_id:
            status = "🏆 Победа"
        elif d["winner_id"] is None and d.get("answered", 1) == 0:
            status = "⚪ Отменена"
        elif d["winner_id"] is None:
            status = "🤝 Ничья"
        else:
            status = "💔 Поражение"
        text += f"• #{d['duel_id']} — {d['p1_score']}:{d['p2_score']} {status}\n"

    kb = InlineKeyboardMarkup(inline_keyboard=[open_buttons]) if open_buttons else None
    await message.answer(text, reply_markup=kb, parse_mode="HTML")


@router.callback_query(F.data.startswith("dend:"))
async def end_duel_from_list(
    callback: CallbackQuery,
    state: FSMContext,
    duel_service: FromDishka[DuelService],
    user_service: FromDishka[UserService],
):
    """Завершить зависшую дуэль прямо из списка."""
    duel_id = int(callback.data.split(":")[1])
    result = await duel_service.end_duel(duel_id, callback.from_user.id)

    if "error" in result:
        await callback.answer(result["error"], show_alert=True)
        return

    await callback.answer("✅ Готово!")
    _cancel_duel_timers(duel_id)

    # Если это была сдача — награда сопернику + уведомление
    if result.get("forfeit") and result.get("opponent_id"):
        await user_service.award_xp(result["opponent_id"], 50)
        await user_service.unlock_achievement(result["opponent_id"], "duel_winner")
        try:
            await callback.bot.send_message(
                result["opponent_id"],
                "🏆 <b>Победа!</b>\n\n"
                "Соперник завершил дуэль. Ты победил! ⚔️ ⭐ +50 XP",
                parse_mode="HTML",
            )
        except Exception as e:
            logger.warning("DUEL: не удалось уведомить победителя: %s", e)

    # Обновляем список (user_id — из callback.from_user, не из callback.message)
    await _show_user_duels(callback.message, duel_service, callback.from_user.id)


# ═══════════════════════════════════════════════
# Сдача / выход
# ═══════════════════════════════════════════════
@router.message(DuelFSM.in_duel, F.text == "❌ Отмена")
async def forfeit_duel(
    message: Message,
    state: FSMContext,
    duel_service: FromDishka[DuelService],
    user_service: FromDishka[UserService],
):
    data = await state.get_data()
    duel_id = data.get("duel_id")
    await state.clear()

    if not duel_id:
        await duel_main(message, state)
        return

    result = await duel_service.forfeit(duel_id, message.from_user.id)
    if not result:
        await duel_main(message, state)
        return

    _cancel_duel_timers(duel_id)
    await user_service.award_xp(result["opponent_id"], 50)
    await user_service.unlock_achievement(result["opponent_id"], "duel_winner")

    try:
        await message.bot.send_message(
            result["opponent_id"],
            "🏆 <b>Победа!</b>\n\n"
            "Соперник сдался. Ты победил в дуэли! ⚔️ ⭐ +50 XP",
            parse_mode="HTML",
        )
    except Exception as e:
        logger.warning("DUEL: не удалось уведомить победителя: %s", e)

    await message.answer(
        "🏳 <b>Ты сдался.</b>\n\n"
        "Соперник получил победу. Реванш? ⚔️",
        reply_markup=duel_menu(),
        parse_mode="HTML",
    )


@router.message(F.text == "🔙 Назад")
async def back_handler(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "👋 Главное меню.",
        reply_markup=main_menu(),
        parse_mode="HTML",
    )