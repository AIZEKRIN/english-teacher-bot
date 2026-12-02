from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message
from dishka.integrations.aiogram import FromDishka

from src.application.services.progress_service import ProgressService
from src.presentation.keyboards import main_menu

router = Router(name="progress")


async def show_progress(message: Message, service: FromDishka[ProgressService]) -> None:
    s = await service.snapshot(message.from_user.id)
    await message.answer(
        f"📊 <b>Твой прогресс</b>\n\n"
        f"⭐ XP: <b>{s['xp']}</b>\n"
        f"🏷 Ранг: <b>{s['rank']}</b>\n"
        f"🔥 Стрик: <b>{s['streak']}</b> дней (рекорд {s['max_streak']})\n"
        f"🧠 Mastery: <b>{s['mastery']}%</b>\n"
        f"📚 Knowledge points: <b>{s['knowledge']}</b>\n"
        f"🔄 На повторение: <b>{s['due']}</b>\n"
        f"❌ Зафиксировано ошибок: <b>{s['mistakes']}</b>",
        reply_markup=main_menu(),
        parse_mode="HTML",
    )


@router.message(Command("stats"))
async def cmd_stats(message: Message, service: FromDishka[ProgressService]) -> None:
    await show_progress(message, service)


@router.message(F.text == "📊 Прогресс")
async def progress(message: Message, service: FromDishka[ProgressService]) -> None:
    await show_progress(message, service)
