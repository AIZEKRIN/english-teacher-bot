from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from dishka.integrations.aiogram import FromDishka

from src.application.services.user_service import UserService
from src.domain.ranks import get_next_rank, get_rank_emoji
from src.infrastructure.config.game_config import ACHIEVEMENTS

router = Router(name="profile")


def _esc(text: str) -> str:
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _xp_tip(remaining: int) -> str:
    tips = []
    if remaining >= 50:
        tips.append("выиграй дуэль ⚔️ (+50 XP)")
    if remaining >= 20:
        tips.append("пройди квиз 🧩 (+20 XP)")
    if remaining >= 15:
        tips.append("угадай песню 🎵 (+15 XP)")
    if remaining >= 10:
        tips.append("пройди тест 📝 (+10 XP)")
    if remaining >= 5:
        tips.append("добавь слово 📖 (+5 XP)")
    return tips[0] if tips else ""


def _render_profile(p: dict) -> str:
    user = p["user"]
    rank_emoji = get_rank_emoji(user.rank)

    text = (
        "👤 <b>Профиль</b>\n\n"
        f"🏷 Имя: {_esc(user.full_name or 'Без имени')}\n"
        f"{rank_emoji} Ранг: <b>{_esc(user.rank)}</b>\n"
        f"⭐ XP: {user.xp}\n"
    )

    next_rank = get_next_rank(user.xp)
    if next_rank:
        next_name, next_xp = next_rank
        remaining = next_xp - user.xp
        pct = user.xp / next_xp
        filled = int(pct * 10)
        bar = "█" * filled + "░" * (10 - filled)
        text += f"   {user.xp}/{next_xp} XP → {next_name}\n"
        text += f"   {bar} {int(pct * 100)}%\n"
        tip = _xp_tip(remaining)
        if tip:
            text += f"💡 <i>Быстрее всего: {tip}</i>\n"
    else:
        text += "   Максимальный ранг! 🌟\n"

    text += (
        f"🔥 Стрик: {user.streak} дней (рекорд: {user.max_streak})\n"
        f"🎯 Точность: <b>{p['accuracy']:.1%}</b>\n"
        f"📚 Уроков пройдено: {p['lessons_completed']}\n"
        f"📖 Слов в словаре: {p['vocab_count']}\n"
        f"🏆 Достижений: {p['achievements_count']}\n"
        f"⚔️ Дуэлей выиграно: {p['duels_won']}\n"
        f"👥 Приглашено друзей: <b>{user.referrals_count or 0}</b>\n\n"
        "<b>🧠 Обучение:</b>\n"
    )

    placement = p.get("placement")
    if placement:
        text += f"  🎯 Уровень: <b>{_esc(placement.cefr_level)}</b>\n"
        if placement.skill_scores:
            skills = " · ".join(f"{_esc(k)} {v}%" for k, v in placement.skill_scores.items())
            text += f"  📊 Навыки: {skills}\n"
    mistake_count = p.get("mistake_count", 0)
    text += f"  ❌ Зафиксировано ошибок: <b>{mistake_count}</b>\n\n"
    if p.get("mistakes"):
        text += "<b>🔎 Последние ошибки:</b>\n"
        for mistake in p["mistakes"][:3]:
            text += (
                f"  • {_esc(mistake.user_answer)} → <b>{_esc(mistake.correct_answer)}</b>"
                f" ({_esc(mistake.lesson_title or 'практика')})\n"
            )
        text += "\n"

    text += "<b>🎖️ Достижения:</b>\n"
    if p["achievements"]:
        for ach_type in p["achievements"]:
            info = ACHIEVEMENTS.get(ach_type, {})
            text += f"  • {_esc(info.get('name', ach_type))}\n"
    else:
        text += "  Пока нет достижений. Продолжай учиться!\n"

    return text


def _profile_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔗 Пригласить друга", callback_data="profile_ref_link")],
        ]
    )


@router.message(Command("profile"))
async def cmd_profile(message: Message, user_service: FromDishka[UserService]) -> None:
    await show_profile(message, user_service)


@router.message(F.text.in_({"👤 Профиль", "📊 Профиль"}))
async def show_profile(
    message: Message,
    user_service: FromDishka[UserService],
) -> None:
    """Показывает профиль 2.0: ранг, стрик, XP, достижения."""
    user_id = message.from_user.id

    # Стрик уже обновлён RegistrationMiddleware для этого сообщения.
    new_achievements = await user_service.check_achievements(user_id)

    profile = await user_service.get_profile(user_id)
    if not profile:
        await message.answer(
            "⚠️ Ты ещё не зарегистрирован!\n\nНажми /start, чтобы начать.",
        )
        return

    await message.answer(
        _render_profile(profile),
        reply_markup=_profile_keyboard(),
        parse_mode="HTML",
    )

    for ach in new_achievements:
        await message.answer(
            f"🎉 <b>Новое достижение!</b>\n\n{_esc(ach['name'])}\n<i>{_esc(ach['desc'])}</i>",
            parse_mode="HTML",
        )


def _ref_text(username: str, user_id: int, referrals: int) -> str:
    link = f"https://t.me/{username}?start=ref_{user_id}"
    return (
        "🔗 <b>Твоя ссылка-приглашение:</b>\n\n"
        f"<code>{link}</code>\n\n"
        f"👥 Ты уже пригласил <b>{referrals}</b> друзей!\n"
        "За каждого друга — по <b>+100 XP</b> вам обоим! 🎁"
    )


@router.message(F.text == "🔗 Пригласить друга")
async def invite_friend(message: Message, user_service: FromDishka[UserService]) -> None:
    """Отдельная кнопка меню «Пригласить друга»: показывает реферальную ссылку."""
    profile = await user_service.get_profile(message.from_user.id)
    referrals = profile["user"].referrals_count if profile else 0
    bot_info = await message.bot.get_me()
    await message.answer(_ref_text(bot_info.username, message.from_user.id, referrals), parse_mode="HTML")


@router.callback_query(F.data == "profile_ref_link")
async def get_ref_link(
    callback: CallbackQuery,
    user_service: FromDishka[UserService],
) -> None:
    """Реферальная ссылка (кнопка из профиля)."""
    user_id = callback.from_user.id
    profile = await user_service.get_profile(user_id)
    referrals = profile["user"].referrals_count if profile else 0
    bot_info = await callback.bot.get_me()
    await callback.message.answer(_ref_text(bot_info.username, user_id, referrals), parse_mode="HTML")
    await callback.answer()


@router.message(F.text == "🏆 Топ")
async def show_leaderboard(
    message: Message,
    user_service: FromDishka[UserService],
) -> None:
    """Таблица лидеров по XP."""
    leaders = await user_service.get_leaderboard(10)
    if not leaders:
        await message.answer("Пока нет данных для рейтинга.")
        return

    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    text = "<b>🏆 Таблица лидеров</b>\n\n"
    for i, user in enumerate(leaders, 1):
        medal = medals.get(i, f"{i}.")
        name = _esc(user.full_name or user.username or f"User{user.user_id}")
        emoji = get_rank_emoji(user.rank)
        text += (
            f"{medal} {name} {emoji} {_esc(user.rank)}"
            f" — <b>{user.xp} XP</b> 🔥{user.streak}\n"
        )

    await message.answer(text, parse_mode="HTML")
