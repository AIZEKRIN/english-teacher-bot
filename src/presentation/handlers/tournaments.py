from aiogram import F, Router
from aiogram.types import Message
from dishka.integrations.aiogram import FromDishka

from src.application.services.tournament_service import TournamentService

router = Router(name="tournaments")


def _esc(text: str) -> str:
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


@router.message(F.text.in_({"🏆 Турниры", "🏆 Турнир"}))
async def show_tournament(
    message: Message,
    tournament_service: FromDishka[TournamentService],
) -> None:
    """Показывает активный турнир: лидеры, приз, своё место."""
    view = await tournament_service.get_view(message.from_user.id)

    text = (
        f"🏆 <b>{_esc(view.name)}</b>\n\n"
        f"{_esc(view.description)}\n\n"
        f"⏳ Осталось: <b>{view.days_left} дн.</b>\n"
        f"🎁 Приз победителю: <b>{view.reward_xp} XP</b>\n\n"
        "<b>📊 Лидеры:</b>\n"
    )

    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    if view.leaders:
        for i, row in enumerate(view.leaders, 1):
            medal = medals.get(i, f"{i}.")
            name = _esc(row.full_name or row.username or f"User{row.user_id}")
            text += f"{medal} {name} — <b>{row.score or 0} XP</b>\n"
    else:
        text += "   Пока никто не участвует. Будь первым! 🔥\n"

    if view.user_position is not None:
        text += (
            f"\n📍 Твоё место: <b>{view.user_position}</b> "
            f"({view.user_score} XP)"
        )
    else:
        text += "\n📍 Ты пока не в таблице — заработай XP, чтобы попасть!"

    text += "\n\n<i>Очки начисляются за любые действия: уроки, тесты, дуэли…</i>"

    await message.answer(text, parse_mode="HTML")
