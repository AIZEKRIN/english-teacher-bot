from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from html import escape

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from dishka.integrations.aiogram import FromDishka

from src.application.services.admin_service import AdminService
from src.application.services.admin_actions_service import AdminActionsService
from src.application.services.premium_service import PremiumService
from src.infrastructure.config.settings import Settings

logger = logging.getLogger(__name__)
router = Router(name="admin")


class AdminFSM(StatesGroup):
    """Состояния ввода админки. Роутер стоит первым в get_routers() и закрыт
    фильтром IsAdmin, поэтому эти состояния не конфликтуют с обычными командами."""
    user_search = State()
    xp_amount = State()
    premium_days = State()
    broadcast_text = State()
    price_edit = State()


CANCEL_TEXT = "❌ Отмена"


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
            [
                InlineKeyboardButton(text="👤 Юзеры", callback_data="admin:usermgr"),
                InlineKeyboardButton(text="📣 Рассылка", callback_data="admin:broadcast"),
            ],
            [
                InlineKeyboardButton(text="⭐ Управление Premium", callback_data="admin:premium"),
                InlineKeyboardButton(text="📜 Журнал", callback_data="admin:audit"),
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
    state: FSMContext,
    settings: FromDishka[Settings],
    service: FromDishka[AdminService],
    actions: FromDishka[AdminActionsService],
    premium_service: FromDishka[PremiumService],
) -> None:
    if not await _guard_callback(callback, settings):
        return
    # Любой переход по меню админки сбрасывает незавершённый ввод.
    await state.clear()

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
        labels = {"routerai": "RouterAI", "ollama": "Ollama", "gemini": "Gemini", "openai": "OpenAI"}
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
            f"RouterAI настроен: <b>{'да' if sys['routerai_configured'] else 'нет'}</b>\n"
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
    elif action == "usermgr":
        await state.set_state(AdminFSM.user_search)
        text = (
            "👤 <b>Управление пользователями</b>\n\n"
            "Отправь <b>Telegram ID</b> пользователя сообщением.\n"
            f"Для выхода отправь {CANCEL_TEXT} или нажми любую кнопку меню."
        )
        await callback.message.answer(text, parse_mode="HTML")
        await callback.answer()
        return
    elif action == "broadcast":
        text = "📣 <b>Рассылка</b>\n\nВыбери аудиторию:"
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="👥 Все", callback_data="adm:bc:all"),
                InlineKeyboardButton(text="⭐ Только Premium", callback_data="adm:bc:premium"),
            ],
            [InlineKeyboardButton(text="⬅️ Админка", callback_data="admin:home")],
        ])
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
        await callback.answer()
        return
    elif action == "premium":
        stats = await premium_service.stats()
        price = await premium_service.get_price()
        text = (
            "⭐ <b>Управление Premium</b>\n\n"
            f"💰 Текущая цена: <b>{price} ⭐</b>\n"
            f"🛒 Куплено подписок: <b>{stats['purchases']}</b>\n"
            f"⭐ Заработано звёзд: <b>{stats['stars_earned']}</b>\n"
            f"👥 Уникальных покупателей: <b>{stats['unique_buyers']}</b>"
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💰 Изменить цену", callback_data="adm:price")],
            [InlineKeyboardButton(text="⬅️ Админка", callback_data="admin:home")],
        ])
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
        await callback.answer()
        return
    elif action == "audit":
        entries = await service.recent_audit(limit=15)
        lines = ["📜 <b>Журнал действий админов</b>", ""]
        if entries:
            for e in entries:
                when = e.created_at.strftime("%d.%m %H:%M") if e.created_at else "—"
                target = f" → <code>{e.target_user_id}</code>" if e.target_user_id else ""
                details = f"\n   <i>{escape(e.details)}</i>" if e.details else ""
                lines.append(f"• {when} <code>{e.admin_id}</code> <b>{escape(e.action)}</b>{target}{details}")
        else:
            lines.append("Пока пусто.")
        text = "\n".join(lines)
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
# ═══════════════════════════════════════════════
# Управление пользователями (FSM)
# ═══════════════════════════════════════════════

def _user_card_text(user) -> str:
    premium = "нет"
    if user.is_premium:
        premium = f"до {user.premium_until.strftime('%d.%m.%Y')}" if user.premium_until else "бессрочно"
    name = escape(user.full_name or user.username or "Без имени")
    return (
        f"👤 <b>{name}</b> <code>{user.user_id}</code>\n\n"
        f"⭐ XP: <b>{user.xp}</b> · 🏷 {escape(user.rank)}\n"
        f"🔥 Стрик: {user.streak}\n"
        f"💎 Premium: <b>{premium}</b>\n"
        f"🚫 Бан: <b>{'ДА' if user.is_banned else 'нет'}</b>"
    )


def _user_card_kb(user) -> InlineKeyboardMarkup:
    ban_btn = (
        InlineKeyboardButton(text="✅ Разбан", callback_data=f"adm:unban:{user.user_id}")
        if user.is_banned
        else InlineKeyboardButton(text="🚫 Бан", callback_data=f"adm:ban:{user.user_id}")
    )
    return InlineKeyboardMarkup(inline_keyboard=[
        [ban_btn],
        [
            InlineKeyboardButton(text="⭐ Выдать Premium", callback_data=f"adm:grant:{user.user_id}"),
            InlineKeyboardButton(text="➕ XP", callback_data=f"adm:xp:{user.user_id}"),
        ],
        [InlineKeyboardButton(text="⬅️ Админка", callback_data="admin:home")],
    ])


async def _show_user_card(message: Message, service: AdminService, user_id: int) -> bool:
    user = await service.user_card(user_id)
    if user is None:
        await message.answer("😕 Пользователь не найден. Проверь ID.", parse_mode="HTML")
        return False
    await message.answer(_user_card_text(user), reply_markup=_user_card_kb(user), parse_mode="HTML")
    return True


@router.message(AdminFSM.user_search, F.text == CANCEL_TEXT)
@router.message(AdminFSM.xp_amount, F.text == CANCEL_TEXT)
@router.message(AdminFSM.premium_days, F.text == CANCEL_TEXT)
@router.message(AdminFSM.broadcast_text, F.text == CANCEL_TEXT)
@router.message(AdminFSM.price_edit, F.text == CANCEL_TEXT)
async def admin_cancel_input(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("❌ Ввод отменён.", reply_markup=_menu(), parse_mode="HTML")


@router.message(AdminFSM.user_search, F.text)
async def admin_user_search(
    message: Message,
    state: FSMContext,
    service: FromDishka[AdminService],
) -> None:
    raw = (message.text or "").strip()
    if not raw.lstrip("-").isdigit():
        await message.answer("⚠️ Нужен числовой Telegram ID. Попробуй ещё раз или отправь ❌ Отмена.")
        return
    await state.clear()
    await _show_user_card(message, service, int(raw))
@router.callback_query(F.data.startswith("adm:ban:") | F.data.startswith("adm:unban:"))
async def admin_ban_toggle(
    callback: CallbackQuery,
    settings: FromDishka[Settings],
    service: FromDishka[AdminService],
    actions: FromDishka[AdminActionsService],
) -> None:
    if not await _guard_callback(callback, settings):
        return
    _, op, raw_id = callback.data.split(":")
    user_id = int(raw_id)
    result = (
        await actions.ban_user(callback.from_user.id, user_id)
        if op == "ban"
        else await actions.unban_user(callback.from_user.id, user_id)
    )
    if "error" in result:
        await callback.answer(result["error"], show_alert=True)
        return
    await callback.answer("🚫 Забанен" if op == "ban" else "✅ Разбанен")
    user = await service.user_card(user_id)
    if user is not None:
        try:
            await callback.message.edit_text(_user_card_text(user), reply_markup=_user_card_kb(user), parse_mode="HTML")
        except TelegramBadRequest:
            pass


@router.callback_query(F.data.startswith("adm:xp:"))
async def admin_xp_start(callback: CallbackQuery, state: FSMContext, settings: FromDishka[Settings]) -> None:
    if not await _guard_callback(callback, settings):
        return
    user_id = int(callback.data.split(":")[2])
    await state.set_state(AdminFSM.xp_amount)
    await state.update_data(target_user_id=user_id)
    await callback.message.answer(
        f"➕ Начисление XP для <code>{user_id}</code>\n\nОтправь сумму числом (можно отрицательную).\nДля выхода: {CANCEL_TEXT}",
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(AdminFSM.xp_amount, F.text)
async def admin_xp_apply(
    message: Message,
    state: FSMContext,
    service: FromDishka[AdminService],
    actions: FromDishka[AdminActionsService],
) -> None:
    raw = (message.text or "").strip()
    if not raw.lstrip("-").isdigit():
        await message.answer("⚠️ Нужно целое число. Попробуй ещё раз или ❌ Отмена.")
        return
    data = await state.get_data()
    await state.clear()
    result = await actions.award_xp(message.from_user.id, data["target_user_id"], int(raw))
    if "error" in result:
        await message.answer(f"⚠️ {result['error']}")
        return
    await message.answer(f"✅ Начислено {result['amount']} XP. Итого: <b>{result['total_xp']}</b>", parse_mode="HTML")
    await _show_user_card(message, service, data["target_user_id"])


@router.callback_query(F.data.startswith("adm:grant:"))
async def admin_grant_start(callback: CallbackQuery, state: FSMContext, settings: FromDishka[Settings]) -> None:
    if not await _guard_callback(callback, settings):
        return
    user_id = int(callback.data.split(":")[2])
    await state.set_state(AdminFSM.premium_days)
    await state.update_data(target_user_id=user_id)
    await callback.message.answer(
        f"⭐ Выдача Premium для <code>{user_id}</code>\n\nОтправь число дней (например, 30).\nДля выхода: {CANCEL_TEXT}",
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(AdminFSM.premium_days, F.text)
async def admin_grant_apply(
    message: Message,
    state: FSMContext,
    service: FromDishka[AdminService],
    actions: FromDishka[AdminActionsService],
) -> None:
    raw = (message.text or "").strip()
    if not raw.isdigit():
        await message.answer("⚠️ Нужно положительное число дней. Попробуй ещё раз или ❌ Отмена.")
        return
    data = await state.get_data()
    await state.clear()
    result = await actions.grant_premium(message.from_user.id, data["target_user_id"], int(raw))
    if "error" in result:
        await message.answer(f"⚠️ {result['error']}")
        return
    until = result["premium_until"].strftime("%d.%m.%Y")
    await message.answer(f"💎 Premium выдан до <b>{until}</b>", parse_mode="HTML")
    await _show_user_card(message, service, data["target_user_id"])
# ═══════════════════════════════════════════════
# Рассылка (FSM + фоновая отправка)
# ═══════════════════════════════════════════════

@router.callback_query(F.data.startswith("adm:bc:"))
async def admin_broadcast_audience(
    callback: CallbackQuery,
    state: FSMContext,
    settings: FromDishka[Settings],
    actions: FromDishka[AdminActionsService],
) -> None:
    if not await _guard_callback(callback, settings):
        return
    audience = callback.data.split(":")[2]
    if audience not in ("all", "premium"):
        await callback.answer("Неизвестная аудитория", show_alert=True)
        return
    recipients = await actions.get_broadcast_audience(audience)
    await state.set_state(AdminFSM.broadcast_text)
    await state.update_data(audience=audience, recipients=len(recipients))
    label = "всем (кроме забаненных)" if audience == "all" else "только Premium"
    await callback.message.answer(
        f"📣 Рассылка: <b>{label}</b>\nПолучателей: <b>{len(recipients)}</b>\n\n"
        f"Отправь текст сообщения (можно HTML-разметку).\nДля выхода: {CANCEL_TEXT}",
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(AdminFSM.broadcast_text, F.text)
async def admin_broadcast_preview(message: Message, state: FSMContext) -> None:
    text = message.text or ""
    if len(text) > 4000:
        await message.answer("⚠️ Слишком длинно (лимит Telegram ~4096). Сократи текст или ❌ Отмена.")
        return
    data = await state.get_data()
    await state.update_data(broadcast_text=text)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Отправить", callback_data="adm:bcsend")],
        [InlineKeyboardButton(text="❌ Отменить", callback_data="admin:home")],
    ])
    await message.answer(
        f"📣 <b>Превью рассылки</b> ({data.get('recipients', '?')} получателей):\n\n{text}\n\n<i>Отправить?</i>",
        reply_markup=kb,
        parse_mode="HTML",
    )


async def _run_broadcast(bot, actions: AdminActionsService, admin_id: int, chat_id: int, text: str, audience: str) -> None:
    """Фоновая задача: не блокирует обработку других апдейтов."""
    try:
        result = await actions.broadcast(bot, admin_id, text, audience)
        await bot.send_message(
            chat_id,
            f"📣 Рассылка завершена: доставлено <b>{result['sent']}</b> из {result['total']}, ошибок {result['failed']}.",
            parse_mode="HTML",
        )
    except Exception:
        logger.exception("ADMIN: рассылка упала")
        try:
            await bot.send_message(chat_id, "⚠️ Рассылка завершилась с ошибкой. Подробности в логах.")
        except Exception:
            pass


@router.callback_query(F.data == "adm:bcsend")
async def admin_broadcast_send(
    callback: CallbackQuery,
    state: FSMContext,
    settings: FromDishka[Settings],
    actions: FromDishka[AdminActionsService],
) -> None:
    if not await _guard_callback(callback, settings):
        return
    data = await state.get_data()
    await state.clear()
    text = data.get("broadcast_text")
    audience = data.get("audience", "all")
    if not text:
        await callback.answer("Текст рассылки потерян — начни заново", show_alert=True)
        return
    await callback.answer("🚀 Запущено")
    await callback.message.answer("🚀 Рассылка запущена в фоне (троттлинг 0.05с). Пришлю итог по завершении.")
    asyncio.create_task(
        _run_broadcast(callback.bot, actions, callback.from_user.id, callback.message.chat.id, text, audience)
    )
# ═══════════════════════════════════════════════
# Управление ценой Premium (FSM, runtime без рестарта)
# ═══════════════════════════════════════════════

@router.callback_query(F.data == "adm:price")
async def admin_price_start(
    callback: CallbackQuery,
    state: FSMContext,
    settings: FromDishka[Settings],
    premium_service: FromDishka[PremiumService],
) -> None:
    if not await _guard_callback(callback, settings):
        return
    price = await premium_service.get_price()
    await state.set_state(AdminFSM.price_edit)
    await callback.message.answer(
        f"💰 Текущая цена Premium: <b>{price} ⭐</b>\n\nОтправь новую цену в звёздах (число от 1 до 100000).\nДля выхода: {CANCEL_TEXT}",
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(AdminFSM.price_edit, F.text)
async def admin_price_apply(
    message: Message,
    state: FSMContext,
    premium_service: FromDishka[PremiumService],
    actions: FromDishka[AdminActionsService],
) -> None:
    raw = (message.text or "").strip()
    if not raw.isdigit():
        await message.answer("⚠️ Нужно целое число звёзд. Попробуй ещё раз или ❌ Отмена.")
        return
    await state.clear()
    try:
        await premium_service.set_price(int(raw))
    except ValueError as exc:
        await message.answer(f"⚠️ {exc}")
        return
    # Фиксируем изменение цены в журнале админ-действий.
    await actions.log_action(message.from_user.id, "set_premium_price", None, f"price={raw}")
    await message.answer(
        f"✅ Цена Premium обновлена: <b>{raw} ⭐</b>\nНовая цена действует сразу, без перезапуска.",
        reply_markup=_menu(),
        parse_mode="HTML",
    )
