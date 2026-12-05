"""Точка входа в English Teacher Bot.

Подключение — НАПРЯМУЮ (как в старом bot.py).
Если когда-нибудь понадобится прокси: добавь в .env строку
    TELEGRAM_PROXY=socks5://127.0.0.1:7890
и установи: pip install aiohttp-socks
"""
import asyncio
import logging
import signal
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramNetworkError
from dishka.integrations.aiogram import setup_dishka
from dotenv import load_dotenv

from src.infrastructure.config.settings import Settings
from src.infrastructure.db.session import create_engine, create_session_factory, init_db, ensure_schema
from src.infrastructure.db.bootstrap import ensure_seed_content
from src.infrastructure.di.container import build_container
from src.infrastructure.logging_setup import setup_logging
from src.infrastructure.scheduler.scheduler import create_scheduler
from src.presentation.handlers import get_routers
from src.infrastructure.health import start_health_server
from src.presentation.middlewares import (
    GlobalErrorMiddleware,
    NetworkRetryMiddleware,
    RegistrationMiddleware,
    LoggingMiddleware,
    RateLimitMiddleware,
)

logger = logging.getLogger(__name__)

load_dotenv()


def _build_session(proxy_url: str | None) -> AiohttpSession:
    """Сессия Telegram: HTTP/SOCKS-прокси из settings.telegram_proxy (.env)."""
    if proxy_url:
        logger.info("🌐 Используется прокси: %s", proxy_url)
        return AiohttpSession(proxy=proxy_url)
    logger.info("🌐 Прямое подключение (без прокси)")
    return AiohttpSession()


def _signal_handler(sig, frame):
    logger.info("📡 Получен сигнал %s, завершаем работу...", sig)
    sys.exit(0)


def _is_proxy_error(exc: BaseException) -> bool:
    msg = str(exc).lower()
    return (
        "proxy" in msg
        or "127.0.0.1" in msg
        or isinstance(exc, ConnectionRefusedError)
        or "connectionrefused" in type(exc).__name__.lower()
    )


async def _start_with_retry(bot: Bot, dp: Dispatcher, max_attempts: int = 5, proxy_url: str | None = None):
    for attempt in range(1, max_attempts + 1):
        try:
            logger.info("🚀 Попытка подключения %d/%d...", attempt, max_attempts)
            await dp.start_polling(bot)
            return
        except TelegramNetworkError as exc:
            logger.warning("🌐 Сеть недоступна: %s", exc)
            if attempt < max_attempts:
                wait = min(2 ** attempt, 30)
                logger.info("⏳ Жду %d секунд перед повторной попыткой...", wait)
                await asyncio.sleep(wait)
            else:
                logger.error("❌ Не удалось подключиться после %d попыток.", max_attempts)
                if proxy_url:
                    logger.error("   Проверь, что прокси запущен: %s", proxy_url)
                else:
                    logger.error("   Проверь интернет / VPN.")
                raise
        except Exception as exc:
            if _is_proxy_error(exc):
                logger.error("")
                logger.error("═" * 60)
                logger.error("❌ ПРОКСИ НЕДОСТУПЕН: %s", proxy_url)
                logger.error("═" * 60)
                logger.error("Что делать:")
                logger.error("  1. Запусти локальный прокси (tgwsapiproxy на 8080)")
                logger.error("  2. Или другой прокси (Tor 9150 / Clash-V2Ray 7890)")
                logger.error("  3. Или закомментируй TELEGRAM_PROXY в .env")
                logger.error("═" * 60)
                raise
            logger.exception("❌ Непредвиденная ошибка при запуске: %s", exc)
            raise


async def main() -> None:
    setup_logging(logging.INFO)

    signal.signal(signal.SIGINT, _signal_handler)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _signal_handler)

    settings = Settings()

    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    if not settings.use_alembic:
        await init_db(engine)
        # Страховка от «no such column»: добавляем недостающие колонки,
        # если dev-база отстала от ORM (create_all их не обновляет).
        schema_changes = await ensure_schema(engine)
        if schema_changes:
            logger.warning("🗄️ Схема БД обновлена автоматически: %s", ", ".join(schema_changes))
    seed_stats = await ensure_seed_content(engine)
    logger.info("🗄️ База данных проверена/инициализирована: уроков=%d, вопросов=%d", seed_stats["lessons"], seed_stats["tests"])

    tg_session = _build_session(settings.telegram_proxy)
    bot = Bot(
        token=settings.bot_token,
        session=tg_session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    from aiogram.types import BotCommand, BotCommandScopeChat, BotCommandScopeDefault

    try:
        await bot.set_my_commands(
            [
                BotCommand(command="start", description="Начать / открыть меню"),
                BotCommand(command="help", description="Помощь"),
                BotCommand(command="profile", description="Мой профиль"),
                BotCommand(command="stats", description="Мой прогресс"),
            ],
            scope=BotCommandScopeDefault(),
        )
    except Exception:
        logger.exception("Не удалось установить основные команды бота; продолжаем запуск")
    for admin_id in settings.admin_ids:
        try:
            await bot.set_my_commands(
                [
                    BotCommand(command="start", description="Начать / открыть меню"),
                    BotCommand(command="help", description="Помощь"),
                    BotCommand(command="profile", description="Мой профиль"),
                    BotCommand(command="stats", description="Мой прогресс"),
                    BotCommand(command="admin", description="Админ-панель"),
                ],
                scope=BotCommandScopeChat(chat_id=admin_id),
            )
        except Exception:
            logger.exception("Не удалось установить команды для администратора %s", admin_id)

    # Персистентный FSM: состояния игр переживают рестарты и автодеплои.
    from src.infrastructure.fsm_storage import SQLiteStorage

    fsm_storage = SQLiteStorage(engine)
    await fsm_storage.init()
    dp = Dispatcher(storage=fsm_storage)

    # ВАЖНО: в aiogram первый зарегистрированный middleware — внешний.
    # NetworkRetry должен стоять СНАРУЖИ GlobalError, иначе глобальный
    # обработчик проглотит TelegramNetworkError до ретраев.
    dp.update.middleware(LoggingMiddleware())
    dp.update.middleware(NetworkRetryMiddleware())
    dp.update.middleware(GlobalErrorMiddleware(admin_ids=settings.admin_ids))
    dp.update.middleware(RateLimitMiddleware(
        limit_per_minute=settings.rate_limit_per_minute,
        admin_ids=settings.admin_ids,
    ))
    dp.message.middleware(RegistrationMiddleware(session_factory=session_factory))

    for router in get_routers():
        dp.include_router(router)

    # Один engine на всё приложение: планировщик, middleware и DI
    # используют общий пул соединений (критично для SQLite-блокировок).
    container = build_container(settings=settings, engine=engine)
    setup_dishka(container=container, router=dp, auto_inject=True)

    # Приоритет настроек ИИ: app_settings (БД) → .env. Накладываем оверрайды
    # из админки на живой AIClient сразу при старте.
    try:
        from src.application.services.ai_management_service import AIManagementService
        from src.application.unit_of_work import UnitOfWork
        from src.infrastructure.ai.ai_client import AIClient

        ai_client = await container.get(AIClient)
        async with session_factory() as session:
            ai_mgmt = AIManagementService(UnitOfWork(session), settings, ai_client)
            await ai_mgmt.apply_db_overrides()
    except Exception:
        logger.exception("⚠️ Не удалось применить настройки ИИ из БД; используем .env")

    health_runner = await start_health_server(settings.health_host, settings.health_port)
    logger.info("❤️ Health server: http://%s:%d/health", settings.health_host, settings.health_port)

    # Сразу после старта восстанавливаем просроченные дуэли.
    # Периодическая задача остаётся ежечасной для дальнейшего контроля.
    try:
        from src.infrastructure.scheduler.scheduler import recover_duels
        await recover_duels(bot, session_factory)
        logger.info("⚔️ Первичное восстановление дуэлей выполнено")
    except Exception:
        logger.exception("⚠️ Первичное восстановление дуэлей не удалось; планировщик продолжит работу")

    scheduler = create_scheduler(bot, session_factory)
    scheduler.start()
    logger.info("⏰ Планировщик запущен (слово дня 9:00, напоминания о повторении 19:00, восстановление дуэлей каждый час, отчёт вс 20:00 МСК)")

    async def _shutdown():
        try:
            scheduler.shutdown(wait=False)
            logger.info("⏰ Планировщик остановлен")
        except Exception as e:
            logger.warning("⚠️ Ошибка остановки планировщика: %s", e)
        try:
            await health_runner.cleanup()
        except Exception:
            pass
        try:
            await bot.session.close()
        except Exception:
            pass
        await engine.dispose()
        await container.close()

    dp.shutdown.register(_shutdown)

    logger.info("🚀 Бот запущен! Нажми Ctrl+C для остановки.")
    await _start_with_retry(bot, dp, proxy_url=settings.telegram_proxy)


if __name__ == "__main__":
    asyncio.run(main())