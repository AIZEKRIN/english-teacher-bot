from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from dishka.integrations.aiogram import FromDishka

from src.application.services import AdaptiveLearningService

router = Router(name="knowledge_map")


def _bar(value: int) -> str:
    filled = round(value / 10)
    return "█" * filled + "░" * (10 - filled)


def _skill_name(skill: str) -> str:
    return {
        "grammar": "Грамматика",
        "vocabulary": "Лексика",
        "listening": "Аудирование",
        "speaking": "Говорение",
        "general": "Общее",
    }.get(skill, skill.title())


def _render(points, summary) -> str:
    text = (
        "🧠 <b>Knowledge Map</b>\n\n"
        f"Среднее mastery: <b>{summary['average']}%</b>\n"
        f"🟢 Освоено: <b>{summary['mastered']}</b> · "
        f"🟡 В работе: <b>{summary['learning']}</b> · "
        f"🔴 Слабые: <b>{summary['weak']}</b>\n"
        f"🔄 К повторению: <b>{summary['due']}</b>\n\n"
    )
    for p in points:
        icon = "🟢" if p.mastery >= 80 else "🟡" if p.mastery >= 40 else "🔴"
        text += f"{icon} <b>{p.title}</b> — {p.level}\n"
        text += f"   {_skill_name(p.skill)} · {_bar(p.mastery)} {p.mastery}%"
        if p.due:
            text += " · 🔄"
        text += "\n"
    return text


@router.message(F.text == "🧠 Knowledge Map")
async def show_knowledge_map(message: Message, adaptive_service: FromDishka[AdaptiveLearningService]) -> None:
    points = await adaptive_service.get_map(message.from_user.id)
    summary = await adaptive_service.summary(message.from_user.id)
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎯 Что учить дальше", callback_data="knowledge:next")],
    ])
    await message.answer(_render(points, summary), reply_markup=keyboard, parse_mode="HTML")


@router.callback_query(F.data == "knowledge:next")
async def next_learning(callback: CallbackQuery, adaptive_service: FromDishka[AdaptiveLearningService]) -> None:
    lessons = await adaptive_service.recommend_lessons(callback.from_user.id, limit=3)
    if not lessons:
        await callback.answer("Пока нет доступных рекомендаций", show_alert=True)
        return
    text = "🎯 <b>Следующие шаги</b>\n\n" + "\n".join(
        f"• <b>{lesson.title}</b> — {lesson.level}" for lesson in lessons
    )
    await callback.message.answer(text, parse_mode="HTML")
    await callback.answer()
