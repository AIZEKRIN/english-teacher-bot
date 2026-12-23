"""📅 План дня: слова на повторение + урок + квесты + настройки рассылки."""
from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from dishka.integrations.aiogram import FromDishka

from src.application.services.engagement_service import EngagementService

router = Router(name="daily_plan")

# Доступные часы рассылки (МСК).
PLAN_HOURS = (7, 8, 9, 12, 19)


def _plan_text(plan: dict, prefs: dict) -> str:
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
    if prefs["optout"]:
        lines += ["", "🔕 Ежедневная рассылка плана <b>отключена</b>."]
    else:
        lines += ["", f"🔔 План приходит в <b>{prefs['hour']:02d}:00</b> (МСК)."]
    return "\n".join(lines)


def _plan_keyboard(prefs: dict) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text="🔄 Обновить", callback_data="plan:refresh")]]
    if prefs["optout"]:
        rows.append([InlineKeyboardButton(text="🔔 Включить план дня", callback_data="plan:optin")])
    else:
        rows.append([InlineKeyboardButton(text="🔕 Отключить план", callback_data="plan:optout")])
    rows.append([
        InlineKeyboardButton(
            text=(("✅ " if prefs["hour"] == h else "") + f"{h}:00"),
            callback_data=f"plan:hour:{h}",
        )
        for h in PLAN_HOURS
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.message(F.text == "📅 План дня")
async def daily_plan(message: Message, engagement: FromDishka[EngagementService]) -> None:
    plan = await engagement.daily_plan(message.from_user.id)
    prefs = await engagement.plan_preferences(message.from_user.id)
    await message.answer(_plan_text(plan, prefs), reply_markup=_plan_keyboard(prefs), parse_mode="HTML")


async def _render(message: Message, user_id: int, engagement: EngagementService, *, edit: bool) -> None:
    plan = await engagement.daily_plan(user_id)
    prefs = await engagement.plan_preferences(user_id)
    text, kb = _plan_text(plan, prefs), _plan_keyboard(prefs)
    if edit:
        try:
            await message.edit_text(text, reply_markup=kb, parse_mode="HTML")
            return
        except Exception:
            pass
    await message.answer(text, reply_markup=kb, parse_mode="HTML")


@router.callback_query(F.data == "plan:refresh")
async def daily_plan_refresh(callback: CallbackQuery, engagement: FromDishka[EngagementService]) -> None:
    await callback.answer("Обновлено")
    await _render(callback.message, callback.from_user.id, engagement, edit=True)


@router.callback_query(F.data == "plan:optout")
async def plan_optout(callback: CallbackQuery, engagement: FromDishka[EngagementService]) -> None:
    await engagement.set_plan_optout(callback.from_user.id, True)
    await callback.answer("Ежедневный план отключён")
    await _render(callback.message, callback.from_user.id, engagement, edit=True)


@router.callback_query(F.data == "plan:optin")
async def plan_optin(callback: CallbackQuery, engagement: FromDishka[EngagementService]) -> None:
    await engagement.set_plan_optout(callback.from_user.id, False)
    await callback.answer("Ежедневный план включён")
    await _render(callback.message, callback.from_user.id, engagement, edit=True)


@router.callback_query(F.data.startswith("plan:hour:"))
async def plan_set_hour(callback: CallbackQuery, engagement: FromDishka[EngagementService]) -> None:
    raw = callback.data.split(":")[2]
    if not raw.isdigit():
        await callback.answer()
        return
    hour = int(raw)
    await engagement.set_plan_hour(callback.from_user.id, hour)
    await callback.answer(f"Время: {hour:02d}:00")
    await _render(callback.message, callback.from_user.id, engagement, edit=True)
