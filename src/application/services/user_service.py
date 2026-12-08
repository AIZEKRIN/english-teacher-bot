from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from src.application.unit_of_work import UnitOfWork
from src.domain.ranks import get_rank_by_xp
from src.infrastructure.config.game_config import ACHIEVEMENTS

logger = logging.getLogger(__name__)


@dataclass
class ActivityResult:
    """Результат обновления активности (стрика)."""
    streak: int = 0
    max_streak: int = 0
    streak_broken: bool = False
    missed_days: int = 0


@dataclass
class XpAwardResult:
    """Результат начисления XP."""
    total_xp: int
    old_rank: str
    new_rank: str | None  # None = ранг не изменился

    @property
    def rank_changed(self) -> bool:
        return self.new_rank is not None


class UserService:
    def __init__(self, uow: UnitOfWork):
        self._uow = uow

    # ---------- базовое ----------

    async def register(self, user_id: int, username: str | None, full_name: str | None):
        async with self._uow:
            return await self._uow.users.get_or_create(user_id, username, full_name)

    async def get_user(self, user_id: int):
        async with self._uow:
            return await self._uow.users.get_by_telegram_id(user_id)

    # ---------- активность / стрик ----------

    async def touch(self, user_id: int) -> ActivityResult | None:
        """Обновляет активность и стрик.

        Логика:
        - тот же день — ничего не меняем;
        - вчера был активен — стрик +1;
        - пропустил день(и) — стрик сгорает, начинается заново с 1.
        """
        async with self._uow:
            user = await self._uow.users.get_by_telegram_id(user_id)
            if user is None:
                return None

            # Стрик считается по календарным дням и должен быть детерминированным
            # для обоих форматов timestamp, которые встречаются в проекте:
            #   - новые записи: UTC-aware datetime;
            #   - legacy/тестовые записи: naive datetime (локальное время).
            #
            # Важно: не переводим UTC-aware timestamp через системный timezone
            # перед сравнением. На границе суток это могло превращать первый
            # touch после register() в "следующий день" и давать streak=2.
            result = ActivityResult(streak=user.streak or 0, max_streak=user.max_streak or 0)
            last = user.last_activity

            if last is None:
                # Совместимость со старыми записями: если дата активности потеряна,
                # сохраняем текущий streak (или начинаем с 1) и восстанавливаем timestamp.
                new_streak = user.streak or 1
                need_update = True
                diff_days = 0
            else:
                if last.tzinfo is not None:
                    # Новые записи хранятся в UTC.
                    now_date = datetime.now(UTC).date()
                    last_date = last.astimezone(UTC).date()
                else:
                    # SQLite отдаёт сохранённые UTC-значения как naive datetime.
                    # Считаем naive-timestamp в UTC — иначе на границе суток
                    # (00:00–03:00 МСК) первый touch после register давал streak=2.
                    now_date = datetime.now(UTC).date()
                    last_date = last.date()

                diff_days = (now_date - last_date).days
                if diff_days == 0:
                    new_streak = user.streak or 0
                    need_update = False
                elif diff_days == 1:
                    new_streak = (user.streak or 0) + 1
                    need_update = True
                else:
                    result.streak_broken = True
                    result.missed_days = diff_days
                    new_streak = 1
                    need_update = True

            if need_update:
                new_max = max(user.max_streak or 0, new_streak)
                await self._uow.users.update_activity(user_id, new_streak, new_max)
                result.streak = new_streak
                result.max_streak = new_max

            return result

    # ---------- XP и ранги ----------

    async def award_xp(self, user_id: int, amount: int) -> XpAwardResult | None:
        """Начисляет XP, при необходимости повышает ранг и пишет очки в турнир."""
        async with self._uow:
            if amount == 0:
                user = await self._uow.users.get_by_telegram_id(user_id)
                if user is None:
                    return None
                return XpAwardResult(total_xp=user.xp, old_rank=user.rank, new_rank=None)
            if amount < 0 and (await self._uow.users.get_by_telegram_id(user_id)) is None:
                return None
            await self._uow.users.add_xp(user_id, amount)
            # Очки в активный турнир (Шаг C)
            try:
                await self._uow.tournaments.add_score_to_active(user_id, amount)
            except AttributeError:
                logger.warning("TournamentRepository недоступен, очки турнира пропущены")
            user = await self._uow.users.get_by_telegram_id(user_id)
            if user is None:
                return None

            old_rank = user.rank
            new_rank = get_rank_by_xp(user.xp)
            changed_rank: str | None = None
            if new_rank != user.rank:
                await self._uow.users.update_rank(user_id, new_rank)
                changed_rank = new_rank

            return XpAwardResult(
                total_xp=user.xp,
                old_rank=old_rank,
                new_rank=changed_rank,
            )

    async def add_xp(self, user_id: int, amount: int) -> None:
        """Простое начисление XP без возврата результата (для штрафов и т.п.)."""
        async with self._uow:
            await self._uow.users.add_xp(user_id, amount)

    async def add_stats(self, user_id: int, correct: int, total: int) -> None:
        """Добавляет статистику ответов."""
        async with self._uow:
            await self._uow.users.add_stats(user_id, correct, total)


    # ---------- обучение / ошибки ----------

    async def record_mistake(
        self,
        user_id: int,
        question: str,
        user_answer: str,
        correct_answer: str,
        explanation: str | None = None,
        lesson_title: str | None = None,
    ) -> None:
        async with self._uow:
            await self._uow.mistakes.add(
                user_id=user_id,
                question=question,
                user_answer=user_answer,
                correct_answer=correct_answer,
                explanation=explanation,
                lesson_title=lesson_title,
            )

    async def get_learning_insights(self, user_id: int) -> dict[str, Any] | None:
        async with self._uow:
            user = await self._uow.users.get_by_telegram_id(user_id)
            if user is None:
                return None
            profile = await self._uow.placement.get(user_id)
            mistakes = await self._uow.mistakes.recent(user_id, 5)
            mistake_count = await self._uow.mistakes.count(user_id)
            return {
                "user": user,
                "placement": profile,
                "mistakes": mistakes,
                "mistake_count": mistake_count,
            }

    async def get_learning_context(self, user_id: int) -> str:
        """Короткий контекст ученика для персонализации AI-ответов."""
        insights = await self.get_learning_insights(user_id)
        if not insights:
            return "Уровень ученика пока неизвестен. Не предполагай его уровень."
        placement = insights.get("placement")
        parts = []
        if placement:
            parts.append(f"предварительный уровень CEFR: {placement.cefr_level}")
            if placement.skill_scores:
                parts.append("навыки: " + ", ".join(f"{k}={v}%" for k, v in placement.skill_scores.items()))
        if insights.get("mistakes"):
            mistakes = "; ".join(
                f"{m.user_answer} → {m.correct_answer}" for m in insights["mistakes"][:3]
            )
            parts.append(f"последние ошибки: {mistakes}")
        return "Контекст ученика: " + ("; ".join(parts) if parts else "данных пока мало")

    # ---------- достижения ----------

    async def unlock_achievement(self, user_id: int, achievement_type: str) -> bool:
        """Выдаёт достижение по типу. True — если выдано впервые."""
        async with self._uow:
            return await self._uow.achievements.unlock(user_id, achievement_type)

    async def check_achievements(self, user_id: int) -> list[dict[str, str]]:
        """Проверяет все достижения, выдаёт новые.

        Возвращает список словарей с ключами type/name/desc для новых достижений.
        """
        async with self._uow:
            user = await self._uow.users.get_by_telegram_id(user_id)
            if user is None:
                return []

            candidates: list[tuple[str, bool]] = [
                ("streak_7", (user.streak or 0) >= 7),
                ("streak_30", (user.streak or 0) >= 30),
                ("night_owl", 0 <= datetime.now().hour < 6),
                (
                    "first_lesson",
                    await self._safe_check(
                        lambda: self._uow.lessons.has_completed_lesson(user_id)
                    ),
                ),
                (
                    "vocab_50",
                    await self._safe_count(
                        lambda: self._uow.vocabulary.count_words(user_id)
                    ) >= 50,
                ),
                (
                    "duel_winner",
                    await self._safe_count(
                        lambda: self._uow.duels.count_wins(user_id)
                    ) >= 1,
                ),
            ]

            newly: list[dict[str, str]] = []
            for ach_type, condition in candidates:
                if not condition:
                    continue
                if await self._uow.achievements.unlock(user_id, ach_type):
                    info = ACHIEVEMENTS.get(ach_type, {})
                    newly.append(
                        {
                            "type": ach_type,
                            "name": info.get("name", ach_type),
                            "desc": info.get("desc", ""),
                        }
                    )
            return newly

    @staticmethod
    async def _safe_check(factory: Callable[[], Any]) -> bool:
        """Проверка условия; если метод репозитория не добавлен — пропускаем."""
        try:
            return bool(await factory())
        except AttributeError:
            logger.warning("Метод репозитория не найден, достижение пропущено")
            return False

    @staticmethod
    async def _safe_count(factory: Callable[[], Any]) -> int:
        """Подсчёт; если метод репозитория не добавлен — возвращаем 0."""
        try:
            return int(await factory())
        except AttributeError:
            logger.warning("Метод репозитория не найден, счётчик = 0")
            return 0

    # ---------- профиль ----------

    async def get_profile(self, user_id: int) -> dict[str, Any] | None:
        """Собирает полные данные профиля из всех репозиториев."""
        async with self._uow:
            user = await self._uow.users.get_by_telegram_id(user_id)
            if user is None:
                return None

            lessons_completed = await self._safe_count(
                lambda: self._uow.lessons.count_completed(user_id)
            )
            vocab_count = await self._safe_count(
                lambda: self._uow.vocabulary.count_words(user_id)
            )
            duels_won = await self._safe_count(
                lambda: self._uow.duels.count_wins(user_id)
            )
            achievements = await self._uow.achievements.get_user_achievements(user_id)
            placement = await self._uow.placement.get(user_id)
            mistakes = await self._uow.mistakes.recent(user_id, 5)
            mistake_count = await self._uow.mistakes.count(user_id)

            accuracy = (
                user.total_correct / user.total_questions
                if user.total_questions
                else 0.0
            )

            return {
                "user": user,
                "lessons_completed": lessons_completed,
                "vocab_count": vocab_count,
                "duels_won": duels_won,
                "achievements": achievements,
                "achievements_count": len(achievements),
                "accuracy": accuracy,
                "placement": placement,
                "mistakes": mistakes,
                "mistake_count": mistake_count,
            }

    # ---------- рефералы ----------

    async def process_referral(self, user_id: int, referrer_id: int) -> bool:
        """Обрабатывает переход по ссылке ref_{referrer_id}.

        True — бонус начислен обоим (+100 XP). Условия:
        - не сам себе;
        - пригласивший существует;
        - приглашённый — новый пользователь (xp == 0) и ещё не был приглашён.
        """
        if user_id == referrer_id:
            return False
        async with self._uow:
            referrer = await self._uow.users.get_by_telegram_id(referrer_id)
            invited = await self._uow.users.get_by_telegram_id(user_id)
            if referrer is None or invited is None:
                return False
            if invited.referred_by is not None or (invited.xp or 0) > 0:
                return False
            claimed = await self._uow.users.set_referral(user_id, referrer_id)
            if not claimed:
                return False
            await self._uow.users.increment_referrals(referrer_id)

        await self.award_xp(user_id, 100)
        await self.award_xp(referrer_id, 100)
        logger.info("REF: пользователь %d приглашён пользователем %d, +100 XP обоим", user_id, referrer_id)
        return True

    # ---------- рейтинг ----------

    async def get_leaderboard(self, limit: int = 10) -> list:
        async with self._uow:
            return await self._uow.users.get_leaderboard(limit)
