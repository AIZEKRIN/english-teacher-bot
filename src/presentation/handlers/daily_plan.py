"""📅 План дня: слова на повторение + рекомендованный урок + квесты."""
from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message
from dishka.integrations.aiogram import FromDishka

from src.application.services.engagement_service import EngagementService

router = Router(name="daily_plan")


@router.message(F.text == "📅 План дня")
async def daily_plan(message: Message, engagement: FromDishka[EngagementService]) -> None:
    plan = await engagement.daily_plan(message.from_user.id)
    lines = ["📅 <b>Твой план на сегодня</b>", ""]
    if plan["due_words"]:
        lines.append(f"🧠 Повтори слова: <b>{plan['due_words']}</b> ждут → «🧠 Словарь»")
    else:
        lines.append("🧠 Слова повторены — отлично! Добавь новые в словаре.")
    lesson = plan["lesson"]
    if lesson:
        lines.append(f"📚 Урок дня: <b>{escape(lesson.title)}</b> ({lesson.level}) → «📚 Уроки»")
    lines.append("🎙 Потренируй произношение → «🎙 Произношение»")
    lines += ["", "<b>🎯 Квесты дня:</b>"]
    for q in plan["quests"]:
        mark = "✅" if q.completed else f"{q.current}/{q.target}"
        lines.append(f"{'✅' if q.completed else '⬜'} {escape(q.description)} — {mark} (+{q.reward_xp} XP)")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Обновить", callback_data="plan:refresh")],
    ])
    await message.answer("\n".join(lines), reply_markup=kb, parse_mode="HTML")


@router.callback_query(F.data == "plan:refresh")
async def daily_plan_refresh(callback, engagement: FromDishka[EngagementService]) -> None:
    await callback.answer("Обновлено")
    plan = await engagement.daily_plan(callback.from_user.id)
    lines = ["📅 <b>Твой план на сегодня</b>", ""]
    if plan["due_words"]:
        lines.append(f"🧠 Повтори слова: <b>{plan['due_words']}</b> ждут")
    else:
        lines.append("🧠 Слова повторены — отлично!")
    lesson = plan["lesson"]
    if lesson:
        lines.append(f"📚 Урок дня: <b>{escape(lesson.title)}</b> ({lesson.level})")
    lines.append("🎙 Потренируй произношение")
    lines += ["", "<b>🎯 Квесты дня:</b>"]
    for q in plan["quests"]:
        mark = "✅" if q.completed else f"{q.current}/{q.target}"
        lines.append(f"{'✅' if q.completed else '⬜'} {escape(q.description)} — {mark} (+{q.reward_xp} XP)")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Обновить", callback_data="plan:refresh")],
    ])
    try:
        await callback.message.edit_text("\n".join(lines), reply_markup=kb, parse_mode="HTML")
    except Exception:
        pass
