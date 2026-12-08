import logging
from html import escape as html_escape

from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message
from dishka.integrations.aiogram import FromDishka

from src.application.services import AssessmentService, UserService
from src.application.services import onboarding_service as ob
from src.application.services.engagement_service import TRIAL_DAYS, EngagementService
from src.presentation.handlers.assessment import offer_assessment
from src.presentation.keyboards import main_menu

logger = logging.getLogger(__name__)
router = Router(name="base")


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    command: CommandStart,
    user_service: FromDishka[UserService],
    assessment_service: FromDishka[AssessmentService],
    engagement: FromDishka[EngagementService],
) -> None:
    """Обработчик /start — регистрирует пользователя, обрабатывает
    реферальный deep link (ref_{user_id}) и показывает меню."""
    user = await user_service.register(
        user_id=message.from_user.id,
        username=message.from_user.username,
        full_name=message.from_user.full_name,
    )

    # Реферальный deep link: https://t.me/<bot>?start=ref_{user_id}
    referral_bonus = False
    args = command.args or ""
    if args.startswith("ref_") and args[4:].isdigit():
        referrer_id = int(args[4:])
        referral_bonus = await user_service.process_referral(message.from_user.id, referrer_id)
        if referral_bonus:
            try:
                friend_name = html_escape(message.from_user.full_name or "друг", quote=False)
                await message.bot.send_message(
                    referrer_id,
                    f"🎉 По твоей ссылке присоединился <b>{friend_name}</b>!\n\n"
                    "Вам обоим начислено <b>+100 XP</b>. 🎁",
                    parse_mode="HTML",
                )
            except Exception as e:
                logger.warning("REF: не удалось уведомить пригласившего %d: %s", referrer_id, e)

    name = html_escape(user.full_name or "друг", quote=False)
    profile = await assessment_service.get_profile(message.from_user.id)
    bonus_line = "\n🎁 Бонус за приглашение: <b>+100 XP</b>!" if referral_bonus else ""
    # Триал Premium новичку (3 дня): конверсия в оплату.
    try:
        if await engagement.grant_trial_if_new(message.from_user.id):
            bonus_line += f"\n💎 Тебе открыт <b>Premium на {TRIAL_DAYS} дня</b> бесплатно — 500 AI-запросов/день!"
    except Exception:
        logger.exception("TRIAL: не удалось выдать триал")

    uow = user_service._uow
    stage = await ob.get_stage(uow, message.from_user.id)

    # Новичок: хук + одна кнопка вместо стены меню (первый вау за 60 сек).
    if stage == ob.STAGE_NEW and profile is None:
        from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🚀 Попробовать прямо сейчас (60 сек)", callback_data="ob:demo")],
            [InlineKeyboardButton(text="Я уже умею, к меню →", callback_data="ob:full")],
        ])
        await message.answer(
            f"👋 Привет, <b>{name}</b>!\n\n"
            "Я — репетитор с ИИ: <b>слышу твою речь</b>, проверяю произношение "
            "и объясняю ошибки на русском.\n\n"
            f"За 60 секунд покажу, что умею.{bonus_line}",
            reply_markup=kb,
            parse_mode="HTML",
        )
        return

    await message.answer(
        f"👋 Привет, <b>{name}</b>!{bonus_line}",
        reply_markup=main_menu(stage),
        parse_mode="HTML",
    )
    if profile is None:
        await offer_assessment(message)
    else:
        await message.answer(
            f"🎯 Твой текущий уровень: <b>{profile.cefr_level}</b>. "
            "Я буду подстраивать задания под него.",
            parse_mode="HTML",
        )

@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    """Команда /help — справка по возможностям бота."""
    await message.answer(
        "📚 <b>Помощь</b>\n\n"
        "Используй кнопки меню или команды:\n"
        "/start — начать / открыть меню\n"
        "/help — эта справка\n"
        "/profile — мой профиль\n"
        "/stats — мой прогресс\n\n"
        "Для администраторов доступна команда /admin.",
        parse_mode="HTML",
        reply_markup=main_menu(),
    )
