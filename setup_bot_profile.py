"""Разовая настройка профиля бота (имя / описания / команды) через Bot API.

Запуск:  python setup_bot_profile.py
Требует BOT_TOKEN в .env. Идемпотентно — можно запускать повторно.
Дублирует тексты из marketing/botfather_texts.md.
"""
import asyncio

from dotenv import load_dotenv

from src.infrastructure.config.settings import Settings

NAME = "Liana | English Tutor"
SHORT_DESCRIPTION = (
    "🎙 Английский с ИИ-репетитором Liana: голос и произношение, уроки, словарь, дуэли, игры."
)
DESCRIPTION = (
    "Liana — твой ИИ-репетитор английского.\n\n"
    "🎙 Голос: оцениваю произношение пословно (0–10) и показываю трудные слова.\n"
    "🧠 Уроки и тесты под твой уровень (A1–C2).\n"
    "📖 Словарь SM-2 — слова возвращаются ровно тогда, когда пора повторить.\n"
    "⚔️ Дуэли, турниры, Лига Чемпионов, XP, ранги и стрики.\n"
    "🤖 AI-чат и разбор ошибок — на русском.\n"
    "🎮 Escape Room, грамматика-квиз и песни.\n\n"
    "Нажми «Старт» — знакомство за 60 секунд 👇"
)
COMMANDS = [
    ("start", "Начать / открыть меню"),
    ("help", "Помощь"),
    ("profile", "Мой профиль"),
    ("stats", "Мой прогресс"),
]


async def main() -> None:
    load_dotenv()
    settings = Settings()

    from aiogram import Bot
    from aiogram.types import BotCommand, BotCommandScopeDefault

    async with Bot(token=settings.bot_token) as bot:
        await bot.set_my_name(name=NAME)
        await bot.set_my_short_description(short_description=SHORT_DESCRIPTION)
        await bot.set_my_description(description=DESCRIPTION)
        await bot.set_my_commands(
            [BotCommand(command=c, description=d) for c, d in COMMANDS],
            scope=BotCommandScopeDefault(),
        )
        me = await bot.get_me()
        print(f"✅ Профиль настроен: @{me.username} — {NAME}")


if __name__ == "__main__":
    asyncio.run(main())
