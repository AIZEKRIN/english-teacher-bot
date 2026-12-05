"""👑 Лига Чемпионов: элита недели + вызов друга."""
from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message
from dishka.integrations.aiogram import FromDishka

from src.application.services.champions_league_service import ChampionsLeagueService
from src.application.services.user_service import UserService

router = Router(name="champions")


@router.message(F.text.in_({"👑 Лига Чемпионов", "/champions"}))
async def show_league(message: Message, league: FromDishka[ChampionsLeagueService]) -> None:
    data = await league.get_league()
    if not data["name"]:
        await message.answer("👑 Лига формируется — зайди в «🏆 Турниры», чтобы участвовать!")
        return
    lines = [
        "👑 <b>Лига Чемпионов</b>",
        f"<i>{escape(data['name'])} · осталось {data['days_left']} дн.</i>",
        "",
        "🎁 Победителю: <b>+200 XP + 7 дней Premium</b>",
        "🏷 Топ-3: скидка 30% на Premium",
        "",
    ]
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    for i, m in enumerate(data["members"], 1):
        crown = "💎" if m["premium"] else ""
        medal = medals.get(i, f"{i}.")
        lines.append(f"{medal} {escape(m['name'])} {crown} — <b>{m['score']} XP</b>")
    if not data["members"]:
        lines.append("Пока пусто — стань первым чемпионом!")
    me_in = any(m["user_id"] == message.from_user.id for m in data["members"])
    if not me_in:
        lines += ["", "📈 Ты пока вне Лиги. Зарабатывай XP в уроках и дуэлях!"]
    bot_info = await message.bot.get_me()
    challenge_link = f"https://t.me/{bot_info.username}?start=ref_{message.from_user.id}"
    lines += ["", f"⚔️ <b>Вызови друга</b> — оба получите +100 XP:\n<code>{challenge_link}</code>"]
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏆 К турниру", callback_data="league:tournament")],
    ])
    await message.answer("\n".join(lines), reply_markup=kb, parse_mode="HTML")


@router.callback_query(F.data == "league:tournament")
async def league_to_tournament(callback, tournament_service) -> None:
    await callback.answer()
    from src.presentation.handlers.tournaments import show_tournament
    # Прямой вызов хендлера невозможен без DI; просто подсказка.
    await callback.message.answer("Нажми «🏆 Турниры» в меню — там таблица и твоё место!")