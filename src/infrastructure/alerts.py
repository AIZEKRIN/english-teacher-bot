"""Алерты владельцу в Telegram: ошибки хендлеров, недоступность AI.

Троттлинг: не чаще одного алерта на тип в 10 минут, чтобы не заспамить.
"""
from __future__ import annotations

import asyncio
import logging
import time

logger = logging.getLogger(__name__)

_COOLDOWN_SECONDS = 600
_last_sent: dict[str, float] = {}


async def notify_admins(bot, admin_ids: list[int], kind: str, text: str) -> None:
    """Шлёт алерт админам (fire-and-forget, ошибки глотаются)."""
    now = time.monotonic()
    # Sentinel None, а не `0`: time.monotonic() отсчитывается от загрузки
    # системы, поэтому на свежем хосте (uptime < cooldown) `now - 0` даёт
    # ложное «уже отправлено» и первый алерт типа молча терялся.
    last = _last_sent.get(kind)
    if last is not None and now - last < _COOLDOWN_SECONDS:
        return
    _last_sent[kind] = now
    for uid in admin_ids:
        try:
            await bot.send_message(uid, f"🚨 <b>Алерт бота</b>\n\n{text}", parse_mode="HTML")
        except Exception as exc:
            logger.warning("ALERT: не доставлено %d: %s", uid, exc)


def schedule_alert(bot, admin_ids: list[int], kind: str, text: str) -> None:
    """Неблокирующая отправка из синхронного/async контекста."""
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(notify_admins(bot, admin_ids, kind, text))
    except RuntimeError:
        pass
