"""Фоновые задачи: слово дня (ежедневно 9:00), напоминания о повторении
(ежедневно 19:00) и еженедельный отчёт (вс 20:00, МСК)."""
import asyncio
import logging
from datetime import UTC, datetime, timedelta
from html import escape
from zoneinfo import ZoneInfo

from aiogram import Bot
from aiogram.exceptions import TelegramRetryAfter
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from src.application.unit_of_work import UnitOfWork
from src.domain.ranks import get_rank_emoji

logger = logging.getLogger(__name__)


async def _send_throttled(bot: Bot, uid: int, text: str, **kwargs) -> None:
    """Отправка с мягкой паузой и однократным ретраем по flood-лимитам Telegram."""
    try:
        await bot.send_message(uid, text, **kwargs)
    except TelegramRetryAfter as e:
        logger.warning("SCHED: flood-лимит для %d, ждём %dс", uid, e.retry_after)
        await asyncio.sleep(e.retry_after + 1)
        await bot.send_message(uid, text, **kwargs)
    finally:
        # Мягкий троттлинг рассылки (~20 сообщений/сек), чтобы не упираться во flood.
        await asyncio.sleep(0.05)

# «Слово дня»: слово выбирается по номеру дня в году — каждый день новое.
# Расширяй список, чтобы цикл повторялся реже!
WORDS_OF_THE_DAY: list[dict] = [
    {
        "word": "serendipity",
        "translation": "счастливая случайность",
        "definition": "a pleasant surprise; finding something good by chance",
        "example": "Meeting my old friend at the airport was pure serendipity.",
        "example_translation": "Встреча со старым другом в аэропорту была чистой воды счастливой случайностью.",
    },
    {
        "word": "resilient",
        "translation": "стойкий, жизнерадостный несмотря на трудности",
        "definition": "able to recover quickly from difficult conditions",
        "example": "Children are often remarkably resilient.",
        "example_translation": "Дети часто удивительно стойкие.",
    },
    {
        "word": "inevitable",
        "translation": "неизбежный",
        "definition": "certain to happen; unavoidable",
        "example": "Change is inevitable, so embrace it.",
        "example_translation": "Изменения неизбежны, так что прими их.",
    },
    {
        "word": "gregarious",
        "translation": "общительный, компанейский",
        "definition": "fond of company; sociable",
        "example": "My brother is a gregarious party animal.",
        "example_translation": "Мой брат — общительный заводила.",
    },
    {
        "word": "ephemeral",
        "translation": "мимолётный, недолговечный",
        "definition": "lasting for a very short time",
        "example": "Fame on social media is often ephemeral.",
        "example_translation": "Слава в соцсетях часто мимолётна.",
    },
    {
        "word": "meticulous",
        "translation": "дотошный, кропотливый",
        "definition": "showing great attention to detail; very careful",
        "example": "She is meticulous about her work.",
        "example_translation": "Она дотошно относится к своей работе.",
    },
    {
        "word": "ambivalent",
        "translation": "испытывающий противоречивые чувства",
        "definition": "having mixed feelings about something",
        "example": "I feel ambivalent about moving to a new city.",
        "example_translation": "Я испытываю противоречивые чувства по поводу переезда в новый город.",
    },
    {
        "word": "ubiquitous",
        "translation": "повсеместный, встречающийся везде",
        "definition": "present or found everywhere",
        "example": "Smartphones have become ubiquitous.",
        "example_translation": "Смартфоны стали повсеместными.",
    },
    {
        "word": "pragmatic",
        "translation": "прагматичный, практичный",
        "definition": "dealing with problems in a practical rather than theoretical way",
        "example": "We need a pragmatic approach to this issue.",
        "example_translation": "Нам нужен прагматичный подход к этой проблеме.",
    },
    {
        "word": "eloquent",
        "translation": "красноречивый, выразительный",
        "definition": "fluent and persuasive in speech or writing",
        "example": "She gave an eloquent speech at the ceremony.",
        "example_translation": "Она произнесла красноречивую речь на церемонии.",
    },
    {
        "word": "tenacious",
        "translation": "цепкий, упорный",
        "definition": "holding firmly to something; persistent",
        "example": "He is a tenacious defender of his ideas.",
        "example_translation": "Он упорно отстаивает свои идеи.",
    },
    {
        "word": "juxtapose",
        "translation": "ставить рядом, сопоставлять",
        "definition": "to place side by side for comparison",
        "example": "The film juxtaposes wealth and poverty.",
        "example_translation": "В фильме богатство и бедность поставлены рядом.",
    },
    {
        "word": "altruistic",
        "translation": "альтруистичный, самоотверженный",
        "definition": "selflessly concerned for the well-being of others",
        "example": "Her altruistic deeds inspired the whole town.",
        "example_translation": "Её самоотверженные поступки вдохновили весь город.",
    },
    {
        "word": "nonchalant",
        "translation": "беззаботный, невозмутимый",
        "definition": "feeling or appearing casually calm and relaxed",
        "example": "He gave a nonchalant shrug and walked away.",
        "example_translation": "Он невозмутимо пожал плечами и ушёл.",
    },
]


def _daily_word() -> dict:
    """Слово дня — по номеру дня в году (каждый день новое, цикл по списку)."""
    day_of_year = datetime.now().timetuple().tm_yday
    return WORDS_OF_THE_DAY[day_of_year % len(WORDS_OF_THE_DAY)]


def _render_daily_word() -> str:
    w = _daily_word()
    return (
        "📖 <b>Слово дня</b>\n\n"
        f"🇬🇧 <b>{w['word']}</b> — {w['translation']}\n\n"
        f"📝 {w['definition']}\n\n"
        f"💬 <i>{w['example']}</i>\n"
        f"   <i>{w['example_translation']}</i>"
    )


# ═══════════════════════════════════════════════
# Задачи
# ═══════════════════════════════════════════════
async def send_daily_word(bot: Bot, session_factory) -> None:
    """Ежедневно в 9:00 — слово дня всем пользователям."""
    async with session_factory() as session:
        uow = UnitOfWork(session)
        user_ids = await uow.users.get_all_user_ids()

    text = _render_daily_word()
    sent, failed = 0, 0
    for uid in user_ids:
        try:
            await _send_throttled(bot, uid, text, parse_mode="HTML")
            sent += 1
        except Exception as e:
            failed += 1
            logger.warning("SCHED: слово дня не доставлено %d: %s", uid, e)
    logger.info("SCHED: слово дня отправлено %d пользователям (ошибок: %d)", sent, failed)


def _render_daily_plan(plan: dict) -> tuple[str, InlineKeyboardMarkup]:
    """Текст и кнопки персонального «Плана на сегодня» (для рассылки 8:00)."""
    lines = ["📅 <b>Твой план на сегодня</b>", ""]
    if plan["due_words"]:
        lines.append(f"🧠 Повтори слова: <b>{plan['due_words']}</b> ждут")
    else:
        lines.append("🧠 Слова на сегодня повторены ✅")
    lesson = plan.get("lesson")
    if lesson:
        lines.append(f"📚 Урок дня: <b>{escape(lesson.title)}</b> ({escape(lesson.level)})")
    lines.append("🎙 Потренируй произношение")
    lines += ["", "<b>🎯 Квесты дня:</b>"]
    for q in plan["quests"]:
        mark = "✅" if q.completed else f"{q.current}/{q.target}"
        lines.append(f"{'✅' if q.completed else '⬜'} {escape(q.description)} — {mark} (+{q.reward_xp} XP)")
    lines += ["", "Маленький шаг каждый день — и уровень растёт 🚀"]

    buttons = []
    if plan["due_words"]:
        buttons.append([InlineKeyboardButton(text="🔄 Повторить слова", callback_data="vocab:review")])
    if lesson:
        buttons.append([InlineKeyboardButton(text=f"📚 {lesson.title}"[:30], callback_data=f"lesson:{lesson.id}")])
    buttons.append([InlineKeyboardButton(text="🎙 Произношение", callback_data="pron:start")])
    buttons.append([InlineKeyboardButton(text="🔕 Отключить план дня", callback_data="plan:optout")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=buttons)


async def send_daily_plans(bot: Bot, session_factory, *, force_hour: int | None = None) -> None:
    """Каждый час: шлёт «План на сегодня» тем, у кого текущий МСК-час = их часу.

    Учитывает отписку (daily_plan_optout_) и дедуп (раз в день).
    force_hour — для тестов (эмулирует текущий час).
    """
    from src.application.services.engagement_service import EngagementService

    now = datetime.now(ZoneInfo("Europe/Moscow"))
    current_hour = force_hour if force_hour is not None else now.hour
    today = now.date().isoformat()

    async with session_factory() as session:
        user_ids = await UnitOfWork(session).users.get_all_user_ids()

    sent, failed = 0, 0
    for uid in user_ids:
        try:
            async with session_factory() as session:
                uow = UnitOfWork(session)
                engagement = EngagementService(uow)
                prefs = await engagement.plan_preferences(uid)
                if prefs["optout"] or prefs["hour"] != current_hour:
                    continue
                if await uow.app_settings.get(f"daily_plan_sent_{uid}") == today:
                    continue  # уже отправляли сегодня
                plan = await engagement.daily_plan(uid)
            text, kb = _render_daily_plan(plan)
            await _send_throttled(bot, uid, text, reply_markup=kb, parse_mode="HTML")
            async with session_factory() as session:
                async with UnitOfWork(session) as uow2:
                    await uow2.app_settings.set(f"daily_plan_sent_{uid}", today)
            sent += 1
        except Exception as e:
            failed += 1
            logger.warning("SCHED: план дня не доставлен %d: %s", uid, e)
    logger.info("SCHED: план дня отправлен %d пользователям (ошибок: %d)", sent, failed)


async def send_weekly_reports(bot: Bot, session_factory) -> None:
    """Каждое воскресенье в 20:00 — отчёт за неделю всем пользователям."""
    async with session_factory() as session:
        uow = UnitOfWork(session)
        users = await uow.users.get_leaderboard(limit=10000)

        # Статистики могут быть недоступны (методы в репозиториях) —
        # не даём одному пользователю сломать рассылку всем
        async def _count(factory) -> int:
            try:
                return int(await factory())
            except AttributeError:
                return 0

        stats: dict[int, dict] = {}
        for user in users:
            uid = user.user_id
            stats[uid] = {
                "lessons": await _count(lambda uid=uid: uow.lessons.count_completed(uid)),
                "words": await _count(lambda uid=uid: uow.vocabulary.count_words(uid)),
                "duel_wins": await _count(lambda uid=uid: uow.duels.count_wins(uid)),
            }

    sent, failed = 0, 0
    for user in users:
        uid = user.user_id
        s = stats.get(uid, {"lessons": 0, "words": 0, "duel_wins": 0})
        emoji = get_rank_emoji(user.rank)
        text = (
            "📊 <b>Еженедельный отчёт</b>\n\n"
            f"🏷 {user.full_name or 'Без имени'}\n"
            f"{emoji} Ранг: <b>{user.rank}</b> — ⭐ {user.xp} XP\n"
            f"🔥 Стрик: {user.streak} дней (рекорд: {user.max_streak})\n\n"
            f"📚 Уроков пройдено: <b>{s['lessons']}</b>\n"
            f"📖 Слов в словаре: <b>{s['words']}</b>\n"
            f"⚔️ Дуэлей выиграно: <b>{s['duel_wins']}</b>\n\n"
            "Отличная неделя! Так держать 💪"
        )
        try:
            await _send_throttled(bot, uid, text, parse_mode="HTML")
            sent += 1
        except Exception as e:
            failed += 1
            logger.warning("SCHED: отчёт не доставлен %d: %s", uid, e)
    logger.info("SCHED: отчёт отправлен %d пользователям (ошибок: %d)", sent, failed)


async def send_reactivation(bot: Bot, session_factory) -> None:
    """Ежедневно в 12:00 — мягкое возвращение «спящих» (3+ дня без активности).

    Не чаще раза в 4 дня на пользователя (по last_activity после отправки не трогаем,
    поэтому используем отдельный флаг через app_settings-ключ на юзера).
    """
    from src.application.services.engagement_service import EngagementService

    async with session_factory() as session:
        uow = UnitOfWork(session)
        users = await EngagementService(uow).inactive_users(days=3)
        # Антиспам: помечаем дату последней реактивации per-user.
        sent = 0
        for user in users:
            key = f"reactivated_{user.user_id}"
            last = await uow.app_settings.get(key)
            now = datetime.now(UTC)
            if last:
                try:
                    if (now - datetime.fromisoformat(last)).days < 4:
                        continue
                except ValueError:
                    pass
            due = await uow.vocabulary.count_due_words(user.user_id)
            text = (
                "👋 Давно не виделись!\n\n"
                + (f"🧠 У тебя <b>{due}</b> слов ждут повторения — не теряй прогресс!\n" if due else "")
                + f"🔥 Твой стрик: {user.streak}. Вернись сегодня и сохрани его!\n\n"
                "Загляни в «📅 План дня» — там всё на сегодня."
            )
            try:
                await _send_throttled(bot, user.user_id, text, parse_mode="HTML")
                sent += 1
                async with uow:
                    await uow.app_settings.set(key, now.isoformat())
            except Exception as e:
                logger.warning("SCHED: реактивация не доставлена %d: %s", user.user_id, e)
    logger.info("SCHED: реактивация отправлена %d пользователям", sent)


async def finish_tournaments(bot: Bot, session_factory) -> None:
    """Каждый час: завершает истёкшие турниры, выдаёт приз победителю, объявляет итоги."""
    from src.application.services.tournament_service import TournamentService
    from src.application.services.user_service import UserService

    async with session_factory() as session:
        uow = UnitOfWork(session)
        results = await TournamentService(uow).finish_expired()

    for r in results:
        # Призы Лиги Чемпионов: победителю Premium-дни, топ-3 — скидка.
        try:
            from src.application.services.champions_league_service import ChampionsLeagueService

            async with session_factory() as session:
                rewards = await ChampionsLeagueService(UnitOfWork(session)).grant_champion_rewards(r)
            if rewards["winner_premium_days"] and r["winner_id"]:
                try:
                    await bot.send_message(
                        r["winner_id"],
                        f"👑 <b>Бонус Лиги Чемпионов:</b> +{rewards['winner_premium_days']} дней Premium бесплатно!",
                        parse_mode="HTML",
                    )
                except Exception:
                    pass
        except Exception:
            logger.exception("LEAGUE: не удалось выдать призы")
        winner_id = r["winner_id"]
        if winner_id:
            async with session_factory() as session:
                users = UserService(UnitOfWork(session))
                await users.award_xp(winner_id, r["reward_xp"])
                await users.unlock_achievement(winner_id, r["reward_badge"])
            try:
                await bot.send_message(
                    winner_id,
                    f"🏆 <b>Ты победил в турнире «{r['name']}»!</b>\n\n"
                    f"Результат: {r['winner_score']} XP за неделю.\n"
                    f"🎁 Приз: <b>+{r['reward_xp']} XP</b> и достижение! 🎖",
                    parse_mode="HTML",
                )
            except Exception as e:
                logger.warning("SCHED: приз-уведомление не доставлено %d: %s", winner_id, e)
        # Объявление остальным участникам.
        for uid in r["participants"]:
            if uid == winner_id:
                continue
            text = (
                f"🏁 Турнир «{r['name']}» завершён!\n\n"
                + (f"🥇 Победитель набрал {r['winner_score']} XP и получил +{r['reward_xp']} XP.\n" if winner_id else "В этот раз без победителя.\n")
                + "Новый турнир уже начался — участвуй! 🏆"
            )
            try:
                await _send_throttled(bot, uid, text, parse_mode="HTML")
            except Exception as e:
                logger.warning("SCHED: итог турнира не доставлен %d: %s", uid, e)
    if results:
        logger.info("SCHED: завершено турниров: %d", len(results))


async def notify_premium_expiring(bot: Bot, session_factory) -> None:
    """Ежедневно 10:00: предупреждает об истечении Premium за ~24 часа."""
    from sqlalchemy import select

    from src.infrastructure.db.models.user_orm import UserORM

    now = datetime.now(UTC)
    soon = now + timedelta(hours=26)
    async with session_factory() as session:
        uow = UnitOfWork(session)
        result = await session.execute(
            select(UserORM).where(UserORM.is_premium.is_(True))
        )
        users = list(result.scalars().all())
        sent = 0
        for user in users:
            until = user.premium_until
            if until is None:
                continue
            if until.tzinfo is None:
                until = until.replace(tzinfo=UTC)
            if not (now < until <= soon):
                continue
            key = f"premium_expiry_notified_{user.user_id}_{until.date().isoformat()}"
            if await uow.app_settings.get(key):
                continue
            text = (
                "💎 <b>Твой Premium заканчивается завтра!</b>\n\n"
                "Продли сейчас, чтобы сохранить 500 AI-запросов/день "
                "и не потерять темп обучения.\n\n"
                "Нажми «⭐ Купить Premium» в главном меню."
            )
            try:
                await _send_throttled(bot, user.user_id, text, parse_mode="HTML")
                sent += 1
                async with uow:
                    await uow.app_settings.set(key, "1")
            except Exception as e:
                logger.warning("SCHED: premium-expiry не доставлено %d: %s", user.user_id, e)
    if sent:
        logger.info("SCHED: уведомлений об истечении Premium: %d", sent)


def _plural_words(n: int) -> str:
    """Русская плюрализация: 1 слово / 2 слова / 5 слов."""
    if n % 10 == 1 and n % 100 != 11:
        return "слово"
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return "слова"
    return "слов"


async def send_review_reminders(bot: Bot, session_factory) -> None:
    """Ежедневно в 19:00 — напоминание пользователям со словами на повторение (SM-2).

    Данные берутся через репозиторий словаря (SQL не пишется в планировщике).
    """
    async with session_factory() as session:
        uow = UnitOfWork(session)
        due = await uow.vocabulary.get_due_counts_by_user()

    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🔄 Повторить сейчас", callback_data="vocab:review")
    ]])
    sent, failed = 0, 0
    for uid, count in due:
        text = (
            f"Привет! У тебя есть <b>{count}</b> {_plural_words(count)}, "
            "которые пора повторить. Не теряй прогресс!"
        )
        try:
            await _send_throttled(bot, uid, text, reply_markup=kb, parse_mode="HTML")
            sent += 1
        except Exception as e:
            failed += 1
            logger.warning("SCHED: напоминание о повторении не доставлено %d: %s", uid, e)
    logger.info("SCHED: напоминания о повторении отправлены %d пользователям (ошибок: %d)", sent, failed)


async def recover_duels(bot: Bot, session_factory) -> None:
    """Восстанавливает таймеры активных дуэлей после рестарта процесса."""
    async with session_factory() as session:
        from src.application.services.duel_service import DuelService
        from src.application.unit_of_work import UnitOfWork
        service=DuelService(UnitOfWork(session))
        expired=await service.recover_expired()
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
    for item in expired:
        if item["finished"]:
            for uid in (item["player1_id"],item["player2_id"]):
                if uid:
                    try: await bot.send_message(uid,f"⚔️ Дуэль #{item['duel_id']} завершена по таймауту после восстановления бота.")
                    except Exception: pass
        elif item.get("next_question") is not None:
            qn=item["next_question"]; q=item["questions"][qn]
            kb=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=str(opt),callback_data=f"dans:{item['duel_id']}:{qn}:{i}")] for i,opt in enumerate(q["options"])])
            text=f"⚔️ <b>Вопрос {qn+1}/{len(item['questions'])}</b>  ⏱️ 15 сек!\n\n{q['question']}"
            for uid in (item["player1_id"],item["player2_id"]):
                if uid:
                    try: await bot.send_message(uid,text,reply_markup=kb,parse_mode="HTML")
                    except Exception: pass
            async with session_factory() as session:
                service=DuelService(UnitOfWork(session)); await service.set_question_deadline(item["duel_id"],qn,15)


# ═══════════════════════════════════════════════
# Фабрика планировщика
# ═══════════════════════════════════════════════
def create_scheduler(bot: Bot, session_factory) -> AsyncIOScheduler:
    """Создаёт и настраивает APScheduler (МСК)."""
    scheduler = AsyncIOScheduler(timezone="Europe/Moscow")

    scheduler.add_job(
        send_daily_word,
        "cron",
        hour=9,
        minute=0,
        args=[bot, session_factory],
        id="daily_word",
        name="Слово дня 9:00",
        replace_existing=True,
    )
    scheduler.add_job(
        recover_duels,
        "interval",
        hours=1,
        args=[bot, session_factory],
        id="duel_recovery",
        name="Восстановление таймеров дуэлей",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        send_review_reminders,
        "cron",
        hour=19,
        minute=0,
        args=[bot, session_factory],
        id="review_reminders",
        name="Напоминание о повторении слов 19:00",
        replace_existing=True,
    )
    scheduler.add_job(
        send_reactivation,
        "cron",
        hour=12,
        minute=0,
        args=[bot, session_factory],
        id="reactivation",
        name="Реактивация спящих 12:00",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        finish_tournaments,
        "interval",
        hours=1,
        args=[bot, session_factory],
        id="tournament_finish",
        name="Завершение турниров + призы",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        notify_premium_expiring,
        "cron",
        hour=10,
        minute=0,
        args=[bot, session_factory],
        id="premium_expiry",
        name="Premium истекает — уведомление 10:00",
        replace_existing=True,
    )
    scheduler.add_job(
        send_weekly_reports,
        "cron",
        day_of_week="sun",
        hour=20,
        minute=0,
        args=[bot, session_factory],
        id="weekly_report",
        name="Еженедельный отчёт (вс 20:00)",
        replace_existing=True,
    )

    scheduler.add_job(
        send_daily_plans,
        "cron",
        minute=0,
        args=[bot, session_factory],
        id="daily_plan",
        name="План дня (по часам пользователей)",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )

    logger.info("SCHED: планировщик настроен (план дня по часам пользователей, слово дня 9:00, напоминания о повторении 19:00, восстановление дуэлей каждый час, отчёт вс 20:00 МСК)")
    _set_scheduler(scheduler)
    return scheduler


_scheduler_ref = None

def _set_scheduler(scheduler: AsyncIOScheduler) -> None:
    global _scheduler_ref
    _scheduler_ref = scheduler


def get_scheduler_snapshot() -> list[dict]:
    if _scheduler_ref is None:
        return []
    result = []
    for job in _scheduler_ref.get_jobs():
        result.append({
            "id": job.id,
            "name": job.name,
            "next_run_time": str(getattr(job, "next_run_time", None) or "—"),
        })
    return result
