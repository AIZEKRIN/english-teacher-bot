from __future__ import annotations

from pathlib import Path
from html import escape

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from dishka.integrations.aiogram import FromDishka

from src.application.services.admin_service import AdminService
from src.infrastructure.config.settings import Settings

router = Router(name="admin")


def _is_admin(user_id: int | None, settings: Settings) -> bool:
    return user_id is not None and user_id in settings.admin_ids


def _deny_message() -> str:
    return "⛔ <b>Нет доступа.</b>\n\nЭта панель доступна только администраторам."


def _menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="👥 Пользователи", callback_data="admin:users"),
                InlineKeyboardButton(text="📚 Контент", callback_data="admin:content"),
            ],
            [
                InlineKeyboardButton(text="🤖 AI", callback_data="admin:ai"),
                InlineKeyboardButton(text="⚙️ Система", callback_data="admin:system"),
            ],
            [
                InlineKeyboardButton(text="⏰ Планировщик", callback_data="admin:scheduler"),
                InlineKeyboardButton(text="📋 Логи", callback_data="admin:logs"),
            ],
            [InlineKeyboardButton(text="🔄 Обновить", callback_data="admin:refresh")],
        ]
    )


def _back() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Админка", callback_data="admin:home")],
            [InlineKeyboardButton(text="🔄 Обновить", callback_data="admin:refresh")],
        ]
    )


async def _render_home(service: AdminService) -> str:
    s = await service.snapshot()
    levels = ", ".join(f"{level}: {count}" for level, count in s["lessons_by_level"]) or "—"
    return (
        "🛠 <b>Админ-панель</b>\n\n"
        f"👥 Пользователей: <b>{s['users']}</b>\n"
        f"📚 Уроков: <b>{s['lessons']}</b>\n"
        f"📝 Тестов: <b>{s['tests']}</b>\n"
        f"📖 Слов в базе: <b>{s['vocabulary']}</b>\n"
        f"⚔️ Активных дуэлей: <b>{s['active_duels']}</b>\n"
        f"🤖 AI-запросов сегодня: <b>{s['ai_requests_today']}</b>\n\n"
        f"📊 Уроки по уровням: {levels}"
    )


@router.message(Command("admin"))
async def cmd_admin(
    message: Message,
    settings: FromDishka[Settings],
    service: FromDishka[AdminService],
) -> None:
    if not _is_admin(message.from_user.id if message.from_user else None, settings):
        await message.answer(_deny_message(), parse_mode="HTML")
        return
    await message.answer(await _render_home(service), reply_markup=_menu(), parse_mode="HTML")


async def _guard_callback(callback: CallbackQuery, settings: Settings) -> bool:
    if _is_admin(callback.from_user.id if callback.from_user else None, settings):
        return True
    await callback.answer("⛔ Нет доступа.", show_alert=True)
    return False


@router.callback_query(F.data.startswith("admin:"))
async def admin_callback(
    callback: CallbackQuery,
    settings: FromDishka[Settings],
    service: FromDishka[AdminService],
) -> None:
    if not await _guard_callback(callback, settings):
        return

    action = callback.data.split(":", 1)[1]
    if action in {"home", "refresh"}:
        text = await _render_home(service)
        try:
            await callback.message.edit_text(text, reply_markup=_menu(), parse_mode="HTML")
        except TelegramBadRequest as exc:
            if "message is not modified" not in str(exc).lower():
                raise
        await callback.answer("Обновлено")
        return

    s = await service.snapshot()
    if action == "users":
        lines = ["👥 <b>Пользователи</b>", "", f"Всего: <b>{s['users']}</b>", "", "<b>Последние регистрации:</b>"]
        for user in s["recent_users"]:
            name = user.full_name or user.username or str(user.user_id)
            lines.append(f"• {name} — <code>{user.user_id}</code>")
        text = "\n".join(lines)
    elif action == "content":
        levels = "\n".join(f"• {level}: {count}" for level, count in s["lessons_by_level"]) or "• нет данных"
        text = (
            "📚 <b>Контент</b>\n\n"
            f"Уроков: <b>{s['lessons']}</b>\n"
            f"Тестов: <b>{s['tests']}</b>\n"
            f"Записей прогресса: <b>{s['progress_rows']}</b>\n"
            f"Слов пользователей: <b>{s['vocabulary']}</b>\n"
            f"Ошибок: <b>{s['mistakes']}</b>\n\n"
            f"<b>Уроки по уровням:</b>\n{levels}"
        )
    elif action == "ai":
        health = await service.ai_status(force=True)
        lines = [
            "🤖 <b>AI</b>",
            "",
            f"Сегодня всего: <b>{s['ai_requests_today']}</b>",
            f"Input tokens: <b>{s['ai_input_tokens_today']}</b>",
            f"Output tokens: <b>{s['ai_output_tokens_today']}</b>",
            "",
            "<b>Провайдеры</b>",
        ]
        labels = {"ollama": "Ollama", "gemini": "Gemini", "openai": "OpenAI"}
        for name, info in health.items():
            online = info.get("online")
            icon = "🟢" if online else "🔴"
            configured = "configured" if info.get("configured") else "not configured"
            lines.append(f"{icon} {labels.get(name, name)} — {configured}; requests={info.get('requests', 0)}; avg={info.get('avg_latency_ms', 0)} ms")
            if info.get("blocked_reason"):
                lines.append(
                    f"   ↳ блокировка: <b>{escape(str(info['blocked_reason']))}</b> "
                    f"({info.get('cooldown_seconds', 0)} сек)"
                )
            elif info.get("last_error"):
                err = escape(str(info["last_error"]))[:180]
                lines.append(f"   ↳ <code>{err}</code>")
        lines.extend([
            "",
            f"Primary: <b>{s['ai_router']['primary']}</b>",
            f"Fallback: <b>{'ON' if s['ai_router']['fallback_enabled'] else 'OFF'}</b>",
            "ℹ️ Provider counters are in-memory since bot start; daily total above is persisted in DB.",
        ])
        text = "\n".join(lines)
    elif action == "system":
        sys = service.system_snapshot()
        text = (
            "⚙️ <b>Система</b>\n\n"
            f"База: <code>{escape(sys['database'])}</code>\n"
            f"AI включён: <b>{'да' if sys['ai_enabled'] else 'нет'}</b>\n"
            f"Ollama: <b>{'ON' if sys['ollama_enabled'] else 'OFF'}</b>\n"
            f"Gemini настроен: <b>{'да' if sys['gemini_configured'] else 'нет'}</b>\n"
            f"OpenAI настроен: <b>{'да' if sys['openai_configured'] else 'нет'}</b>\n"
            f"Primary: <b>{escape(sys['primary'])}</b>\n"
            f"Fallback: <b>{'ON' if sys['fallback'] else 'OFF'}</b>\n"
            f"Health: <code>{escape(sys['health'])}</code>\n"
            f"Админов: <b>{sys['admins']}</b>"
        )
    elif action == "scheduler":
        jobs = s["scheduler"]
        if jobs:
            lines = ["⏰ <b>Планировщик</b>", ""]
            for job in jobs:
                lines.append(f"• <b>{job['name']}</b> — {job['next_run_time']}")
            text = "\n".join(lines)
        else:
            text = "⏰ <b>Планировщик</b>\n\nНет активного экземпляра планировщика."
    elif action == "logs":
        path = Path("logs/bot.log")
        if not path.exists():
            text = "📋 <b>Логи</b>\n\nФайл logs/bot.log пока не найден."
        else:
            try:
                lines = path.read_text(encoding="utf-8", errors="replace").splitlines()[-18:]
                body = escape("\n".join(lines))
                if len(body) > 3500:
                    body = body[-3500:]
                text = f"📋 <b>Последние логи</b>\n\n<pre>{body}</pre>"
            except OSError as exc:
                text = f"📋 <b>Логи</b>\n\nНе удалось прочитать лог: <code>{exc}</code>"
    else:
        await callback.answer("Неизвестный раздел", show_alert=True)
        return

    try:
        await callback.message.edit_text(text, reply_markup=_back(), parse_mode="HTML")
    except TelegramBadRequest as exc:
        if "message is not modified" not in str(exc).lower():
            raise
    await callback.answer()
