from __future__ import annotations

import asyncio
import logging
from html import escape
from pathlib import Path

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from dishka.integrations.aiogram import FromDishka

from src.application.services.admin_actions_service import AdminActionsService
from src.application.services.admin_service import AdminService
from src.application.services.ai_management_service import POPULAR_MODELS, AIManagementService
from src.application.services.ai_pricing_service import AIPricingService
from src.application.services.metrics_service import MetricsService
from src.application.services.premium_service import PremiumService
from src.application.unit_of_work import UnitOfWork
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
    league_edit = State()
    ai_key_edit = State()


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
            [InlineKeyboardButton(text="🤖 Управление ИИ", callback_data="admin:aimgr")],
            [InlineKeyboardButton(text="💸 Расходы на ИИ", callback_data="admin:costs")],
            [InlineKeyboardButton(text="👑 Настройки Лиги", callback_data="admin:league")],
            [InlineKeyboardButton(text="📈 Аналитика", callback_data="admin:analytics")],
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


_ONBOARDING_STAGES = (
    ("new", "🚀 Зашёл в бот"),
    ("demo_done", "🎙 Прошёл демо"),
    ("tested", "🧭 Прошёл тест уровня"),
    ("lesson_done", "📚 Первый урок"),
    ("graduate", "🎓 Всё открыто"),
)


def _render_analytics(s: dict) -> str:
    """Рендер продуктового снапшота с понятными пояснениями к метрикам."""
    r = s["retention"]
    lines = [
        "📈 <b>Продуктовая аналитика</b>",
        "<i>Что происходит с пользователями бота</i>",
        "",
        "👥 <b>Аудитория</b>",
        f"• Всего пользователей: <b>{s['users_total']}</b>",
        f"• Новые: <b>{s['new_1d']}</b> за сутки · <b>{s['new_7d']}</b> за 7 дней",
        f"• 💎 Premium активен: <b>{s['premium_active']}</b> · 🧭 прошли диагностику: <b>{s['placement_done']}</b>",
        "",
        "⚡ <b>Активность</b> <i>(сколько заходили в бот)</i>",
        f"• DAU — за сутки: <b>{s['dau']}</b>",
        f"• WAU — за 7 дней: <b>{s['wau']}</b>",
        f"• MAU — за 30 дней: <b>{s['mau']}</b>",
        "",
        "🔁 <b>Возвращаемость</b> <i>(доля тех, кто вернулся)</i>",
        f"• D1 — вернулись на след. день: <b>{r['d1']}%</b> (из {r['d1_cohort']} новых)",
        f"• D7 — вернулись через неделю: <b>{r['d7']}%</b> (из {r['d7_cohort']} новых)",
        "",
        "🧩 <b>Воронка онбординга</b> <i>(докуда дошёл новичок)</i>",
    ]
    funnel = s.get("onboarding_funnel") or {}
    for stage, label in _ONBOARDING_STAGES:
        lines.append(f"• {label}: <b>{funnel.get(stage, 0)}</b>")
    lines += [
        "",
        "<i>Пока пользователей мало — цифры шумят. Это ориентир, а не приговор.</i>",
    ]
    return "\n".join(lines)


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
    ai_mgmt: FromDishka[AIManagementService],
    uow: FromDishka[UnitOfWork],
    metrics_service: FromDishka[MetricsService],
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
        labels = {"routerai": "RouterAI"}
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
            "Провайдер: <b>RouterAI</b> (единственный)",
            "ℹ️ Счётчики — с момента старта бота; дневной итог выше хранится в БД.",
        ])
        text = "\n".join(lines)
    elif action == "system":
        sys = service.system_snapshot()
        text = (
            "⚙️ <b>Система</b>\n\n"
            f"База: <code>{escape(sys['database'])}</code>\n"
            f"AI включён: <b>{'да' if sys['ai_enabled'] else 'нет'}</b>\n"
            f"RouterAI настроен: <b>{'да' if sys['routerai_configured'] else 'нет'}</b>\n"
            f"Провайдер: <b>{escape(sys['primary'])}</b> (единственный)\n"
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
    elif action == "aimgr":
        text, kb = await _render_ai_management(ai_mgmt)
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
        await callback.answer()
        return
    elif action == "league":
        from src.application.services.champions_league_service import ChampionsLeagueService

        text, kb = await _render_league_settings(ChampionsLeagueService(uow))
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
        await callback.answer()
        return
    elif action == "costs":
        text, kb = await _render_costs(service, uow)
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
    elif action == "analytics":
        text = _render_analytics(await metrics_service.product_snapshot())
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
# Управление ИИ (ключ/модель в app_settings, runtime без рестарта)
# ═══════════════════════════════════════════════

async def _render_ai_management(ai_mgmt: AIManagementService) -> tuple[str, InlineKeyboardMarkup]:
    st = await ai_mgmt.status()
    key_line = (
        f"🔑 Ключ: <b>настроен</b> (<code>{escape(st['key_masked'])}</code>, источник: {st['key_source']})"
        if st["key_configured"]
        else "🔑 Ключ: <b>НЕ настроен</b>"
    )
    text = (
        "🤖 <b>Управление ИИ</b>\n\n"
        f"Провайдер: <b>{st['provider']}</b> ({'включён' if st['enabled'] else 'выключен'})\n"
        f"🧠 Модель: <b>{escape(st['model'])}</b> (источник: {st['model_source']})\n"
        f"{key_line}\n\n"
        "<i>Изменения применяются сразу, без перезапуска бота.\n"
        "Приоритет: значения из БД → .env как fallback.</i>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔑 Изменить API-ключ", callback_data="adm:aikey")],
        [InlineKeyboardButton(text="🧠 Выбрать модель", callback_data="adm:aimodel")],
        [InlineKeyboardButton(text="📊 Статистика", callback_data="adm:aistats")],
        [InlineKeyboardButton(text="♻️ Сбросить к .env", callback_data="adm:aireset")],
        [InlineKeyboardButton(text="⬅️ Админка", callback_data="admin:home")],
    ])
    return text, kb


@router.callback_query(F.data == "adm:aikey")
async def admin_ai_key_start(
    callback: CallbackQuery,
    state: FSMContext,
    settings: FromDishka[Settings],
) -> None:
    if not await _guard_callback(callback, settings):
        return
    await state.set_state(AdminFSM.ai_key_edit)
    await callback.message.answer(
        "🔑 Отправь новый <b>RouterAI API-ключ</b> сообщением.\n\n"
        "⚠️ После отправки удали сообщение с ключом из чата (Telegram хранит историю).\n"
        f"Для выхода: {CANCEL_TEXT}",
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(AdminFSM.ai_key_edit, F.text == CANCEL_TEXT)
async def admin_ai_key_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("❌ Ввод отменён.", reply_markup=_menu(), parse_mode="HTML")


@router.message(AdminFSM.ai_key_edit, F.text)
async def admin_ai_key_apply(
    message: Message,
    state: FSMContext,
    ai_mgmt: FromDishka[AIManagementService],
    actions: FromDishka[AdminActionsService],
) -> None:
    raw = (message.text or "").strip()
    try:
        await ai_mgmt.set_api_key(raw)
    except ValueError as exc:
        await message.answer(f"⚠️ {exc}\nПопробуй ещё раз или {CANCEL_TEXT}.")
        return
    await state.clear()
    # Ключ в журнал НЕ пишем — только факт изменения.
    await actions.log_action(message.from_user.id, "set_routerai_key", None, "key updated via admin panel")
    # Удаляем сообщение админа с ключом, чтобы секрет не оставался в истории чата.
    try:
        await message.delete()
    except Exception:
        pass
    await message.answer(
        "✅ API-ключ RouterAI сохранён и применён <b>без перезапуска</b>.\n"
        "⚠️ Если моё удаление не сработало — удали своё сообщение с ключом вручную.",
        reply_markup=_menu(),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "adm:aimodel")
async def admin_ai_model_menu(
    callback: CallbackQuery,
    settings: FromDishka[Settings],
    ai_mgmt: FromDishka[AIManagementService],
) -> None:
    if not await _guard_callback(callback, settings):
        return
    current = await ai_mgmt.effective_model()
    rows = []
    for i, (model_id, label) in enumerate(POPULAR_MODELS):
        mark = "✅ " if model_id == current else ""
        rows.append([InlineKeyboardButton(text=f"{mark}{label}", callback_data=f"adm:aisetmodel:{i}")])
    rows.append([InlineKeyboardButton(text="⬅️ Управление ИИ", callback_data="admin:aimgr")])
    await callback.message.edit_text(
        f"🧠 <b>Выбор модели RouterAI</b>\n\nТекущая: <b>{escape(current)}</b>\n\nВыбери модель:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:aisetmodel:"))
async def admin_ai_model_apply(
    callback: CallbackQuery,
    settings: FromDishka[Settings],
    ai_mgmt: FromDishka[AIManagementService],
    actions: FromDishka[AdminActionsService],
) -> None:
    if not await _guard_callback(callback, settings):
        return
    idx = int(callback.data.split(":")[2])
    if not 0 <= idx < len(POPULAR_MODELS):
        await callback.answer("Неизвестная модель", show_alert=True)
        return
    model_id = POPULAR_MODELS[idx][0]
    await ai_mgmt.set_model(model_id)
    await actions.log_action(callback.from_user.id, "set_routerai_model", None, f"model={model_id}")
    await callback.answer(f"✅ Модель: {model_id}")
    text, kb = await _render_ai_management(ai_mgmt)
    try:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    except TelegramBadRequest:
        pass


@router.callback_query(F.data == "adm:aistats")
async def admin_ai_stats(
    callback: CallbackQuery,
    settings: FromDishka[Settings],
    service: FromDishka[AdminService],
) -> None:
    if not await _guard_callback(callback, settings):
        return
    s = await service.snapshot()
    router = s["ai_router"].get("providers", {})
    rai = router.get("routerai", {})
    text = (
        "📊 <b>Статистика ИИ за сегодня</b>\n\n"
        f"Запросов всего: <b>{s['ai_requests_today']}</b>\n"
        f"Input tokens: <b>{s['ai_input_tokens_today']}</b>\n"
        f"Output tokens: <b>{s['ai_output_tokens_today']}</b>\n\n"
        "<b>RouterAI с момента старта бота:</b>\n"
        f"Запросов: <b>{rai.get('requests', 0)}</b> · ошибок: {rai.get('failures', 0)}\n"
        f"Средняя задержка: {rai.get('avg_latency_ms', 0)} мс\n"
        f"Статус: {'🟢 online' if rai.get('online') else '🔴 offline/не проверялся'}"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Управление ИИ", callback_data="admin:aimgr")],
    ])
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data == "adm:aireset")
async def admin_ai_reset(
    callback: CallbackQuery,
    settings: FromDishka[Settings],
    ai_mgmt: FromDishka[AIManagementService],
    actions: FromDishka[AdminActionsService],
) -> None:
    if not await _guard_callback(callback, settings):
        return
    await ai_mgmt.reset_to_env()
    await actions.log_action(callback.from_user.id, "reset_routerai_settings", None, "reverted to .env")
    await callback.answer("♻️ Настройки ИИ сброшены к .env")
    text, kb = await _render_ai_management(ai_mgmt)
    try:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    except TelegramBadRequest:
        pass


# ═══════════════════════════════════════════════
# Расходы на ИИ (₽): сегодня / неделя / месяц / всё время
# ═══════════════════════════════════════════════

# ═══════════════════════════════════════════════
# Настройки Лиги Чемпионов (runtime из админки)
# ═══════════════════════════════════════════════

_LEAGUE_FIELDS = {
    "name": ("league_name", "✏️ Название турнира", False),
    "desc": ("league_description", "📝 Описание турнира", False),
    "xp": ("league_reward_xp", "🎁 Приз победителю (XP)", True),
    "days": ("league_winner_premium_days", "💎 Дни Premium победителю", True),
    "disc": ("league_discount_percent", "🏷 Скидка топ-3 (%)", True),
    "size": ("league_size", "📊 Размер лиги", True),
}


async def _render_league_settings(league) -> tuple[str, InlineKeyboardMarkup]:
    cfg = await league.get_settings()
    text = (
        "👑 <b>Настройки Лиги Чемпионов</b>\n\n"
        f"✏️ Название: <b>{escape(str(cfg['league_name']))}</b>\n"
        f"📝 Описание: {escape(str(cfg['league_description']))}\n"
        f"🎁 Приз победителю: <b>{cfg['league_reward_xp']} XP</b>\n"
        f"💎 Premium победителю: <b>{cfg['league_winner_premium_days']} дней</b>\n"
        f"🏷 Скидка топ-3: <b>{cfg['league_discount_percent']}%</b>\n"
        f"📊 Размер лиги: <b>{cfg['league_size']}</b>\n\n"
        "<i>Изменения применяются сразу, без перезапуска.\n"
        "Название/приз обновляют и текущий турнир.</i>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✏️ Название", callback_data="adm:lg:name"),
            InlineKeyboardButton(text="📝 Описание", callback_data="adm:lg:desc"),
        ],
        [
            InlineKeyboardButton(text="🎁 Приз XP", callback_data="adm:lg:xp"),
            InlineKeyboardButton(text="💎 Дни Premium", callback_data="adm:lg:days"),
        ],
        [
            InlineKeyboardButton(text="🏷 Скидка %", callback_data="adm:lg:disc"),
            InlineKeyboardButton(text="📊 Размер", callback_data="adm:lg:size"),
        ],
        [InlineKeyboardButton(text="⬅️ Админка", callback_data="admin:home")],
    ])
    return text, kb


@router.callback_query(F.data.startswith("adm:lg:"))
async def admin_league_edit_start(
    callback: CallbackQuery,
    state: FSMContext,
    settings: FromDishka[Settings],
) -> None:
    if not await _guard_callback(callback, settings):
        return
    field = callback.data.split(":")[2]
    if field not in _LEAGUE_FIELDS:
        await callback.answer("Неизвестный параметр", show_alert=True)
        return
    _, label, is_num = _LEAGUE_FIELDS[field]
    await state.set_state(AdminFSM.league_edit)
    await state.update_data(league_field=field)
    hint = "Отправь число" if is_num else "Отправь текст"
    await callback.message.answer(
        f"{label}\n\n{hint} сообщением.\nДля выхода: {CANCEL_TEXT}",
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(AdminFSM.league_edit, F.text == CANCEL_TEXT)
async def admin_league_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("❌ Ввод отменён.", reply_markup=_menu(), parse_mode="HTML")


@router.message(AdminFSM.league_edit, F.text)
async def admin_league_apply(
    message: Message,
    state: FSMContext,
    uow: FromDishka[UnitOfWork],
    actions: FromDishka[AdminActionsService],
) -> None:
    from src.application.services.champions_league_service import ChampionsLeagueService

    data = await state.get_data()
    field = data.get("league_field")
    if field not in _LEAGUE_FIELDS:
        await state.clear()
        return
    key, label, is_num = _LEAGUE_FIELDS[field]
    raw = (message.text or "").strip()
    if is_num and not raw.isdigit():
        await message.answer(f"⚠️ Нужно целое число. Попробуй ещё раз или {CANCEL_TEXT}.")
        return
    league = ChampionsLeagueService(uow)
    try:
        await league.set_setting(key, int(raw) if is_num else raw)
    except ValueError as exc:
        await message.answer(f"⚠️ {exc}\nПопробуй ещё раз или {CANCEL_TEXT}.")
        return
    await state.clear()
    await actions.log_action(message.from_user.id, "league_setting", None, f"{key}={raw}")
    text, kb = await _render_league_settings(league)
    await message.answer(f"✅ {label}: обновлено!\n\n{text}", reply_markup=kb, parse_mode="HTML")


def _fmt_rub(v: float) -> str:
    return f"{v:.2f}" if v >= 0.01 else f"{v:.4f}"


async def _render_costs(service: AdminService, uow: UnitOfWork) -> tuple[str, InlineKeyboardMarkup]:
    report = await service.cost_report()
    pricing = AIPricingService(uow)
    age = await pricing.prices_age_hours()
    prices_note = f"цены обновлены {age:.0f} ч назад" if age is not None else "цены: дефолтный снимок каталога"
    today = report["today"]
    lines = [
        "💸 <b>Расходы на ИИ</b>",
        "",
        f"<b>Сегодня: {_fmt_rub(today['cost_rub'])} ₽</b> ({today['requests']} запросов)",
    ]
    for row in today["by_model"]:
        lines.append(f"  • {escape(row['model'])}: {_fmt_rub(row['cost_rub'])} ₽ ({row['requests']} запр.)")
    if today["tts_chars"]:
        lines.append(f"  🔊 Озвучка: {today['tts_chars']} символов")
    lines += [
        "",
        f"За 7 дней: <b>{_fmt_rub(report['week']['cost_rub'])} ₽</b> ({report['week']['requests']} запр.)",
        f"За 30 дней: <b>{_fmt_rub(report['month']['cost_rub'])} ₽</b> ({report['month']['requests']} запр.)",
        f"Всё время: <b>{_fmt_rub(report['all']['cost_rub'])} ₽</b> ({report['all']['requests']} запр.)",
        "",
        "🎙 Распознавание речи (Whisper): <b>бесплатно</b> (локально на сервере)",
        f"<i>Токены сегодня: in={today['input_tokens']}, out={today['output_tokens']}; {prices_note}.</i>",
    ]
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Обновить цены из каталога", callback_data="adm:prices")],
        [InlineKeyboardButton(text="⬅️ Админка", callback_data="admin:home")],
    ])
    return "\n".join(lines), kb


@router.callback_query(F.data == "adm:prices")
async def admin_refresh_prices(
    callback: CallbackQuery,
    settings: FromDishka[Settings],
    service: FromDishka[AdminService],
    uow: FromDishka[UnitOfWork],
    actions: FromDishka[AdminActionsService],
) -> None:
    if not await _guard_callback(callback, settings):
        return
    try:
        count = await AIPricingService(uow).refresh_prices()
        await actions.log_action(callback.from_user.id, "refresh_ai_prices", None, f"models={count}")
        await callback.answer(f"✅ Цены обновлены ({count} моделей)")
    except Exception as exc:
        await callback.answer(f"⚠️ Не удалось: {str(exc)[:120]}", show_alert=True)
        return
    text, kb = await _render_costs(service, uow)
    try:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    except TelegramBadRequest:
        pass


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
