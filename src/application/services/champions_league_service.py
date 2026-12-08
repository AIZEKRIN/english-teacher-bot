"""👑 Лига Чемпионов: элита недели, призы Premium-днями, вызов друга."""
from __future__ import annotations

import logging
from datetime import UTC, datetime

from src.application.unit_of_work import UnitOfWork

logger = logging.getLogger(__name__)

LEAGUE_SIZE = 10
WINNER_PREMIUM_DAYS = 7
TOP3_DISCOUNT_KEY_PREFIX = "champion_discount_"

# Ключи runtime-настроек Лиги (управляются из админки без рестарта).
KEY_NAME = "league_name"
KEY_DESC = "league_description"
KEY_REWARD_XP = "league_reward_xp"
KEY_PREMIUM_DAYS = "league_winner_premium_days"
KEY_DISCOUNT = "league_discount_percent"
KEY_SIZE = "league_size"

DEFAULTS = {
    KEY_NAME: "🔥 Неделя грамматики",
    KEY_DESC: "Кто больше заработает XP за неделю?",
    KEY_REWARD_XP: 200,
    KEY_PREMIUM_DAYS: 7,
    KEY_DISCOUNT: 30,
    KEY_SIZE: 10,
}


class ChampionsLeagueService:
    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    # ─── Runtime-настройки (БД → дефолт) ───

    async def get_settings(self) -> dict:
        result = {}
        for key, default in DEFAULTS.items():
            raw = await self._uow.app_settings.get(key)
            if raw is None:
                result[key] = default
            elif isinstance(default, int):
                try:
                    result[key] = int(raw)
                except ValueError:
                    result[key] = default
            else:
                result[key] = raw or default
        return result

    async def set_setting(self, key: str, value) -> None:
        if key not in DEFAULTS:
            raise ValueError("Неизвестная настройка Лиги")
        if key == KEY_REWARD_XP:
            value = int(value)
            if not 0 <= value <= 10000:
                raise ValueError("Приз XP: от 0 до 10000")
        elif key == KEY_PREMIUM_DAYS:
            value = int(value)
            if not 0 <= value <= 90:
                raise ValueError("Дни Premium: от 0 до 90")
        elif key == KEY_DISCOUNT:
            value = int(value)
            if not 0 <= value <= 90:
                raise ValueError("Скидка: от 0 до 90%")
        elif key == KEY_SIZE:
            value = int(value)
            if not 3 <= value <= 50:
                raise ValueError("Размер лиги: от 3 до 50")
        else:
            value = str(value).strip()
            if not value or len(value) > 120:
                raise ValueError("Текст: от 1 до 120 символов")
        async with self._uow:
            await self._uow.app_settings.set(key, str(value))
            # Активный турнир обновляем сразу (имя/описание/приз).
            if key in (KEY_NAME, KEY_DESC, KEY_REWARD_XP):
                t = await self._uow.tournaments.get_active()
                if t is not None:
                    if key == KEY_NAME:
                        t.name = str(value)
                    elif key == KEY_DESC:
                        t.description = str(value)
                    else:
                        t.reward_xp = int(value)
        logger.info("LEAGUE: настройка %s = %s", key, value)

    async def get_league(self) -> dict:
        """Топ недели из активного турнира + признак Premium у каждого."""
        tournament = await self._uow.tournaments.get_active()
        if tournament is None:
            return {"name": None, "members": [], "days_left": 0}
        settings = await self.get_settings()
        leaders = await self._uow.tournaments.get_leaderboard(tournament.id, limit=settings[KEY_SIZE])
        members = []
        for row in leaders:
            user = await self._uow.users.get_by_telegram_id(int(row.user_id))
            premium = False
            if user is not None and user.is_premium:
                until = user.premium_until
                if until is None:
                    premium = True
                else:
                    if until.tzinfo is None:
                        until = until.replace(tzinfo=UTC)
                    premium = until > datetime.now(UTC)
            members.append({
                "user_id": int(row.user_id),
                "name": row.full_name or row.username or f"User{row.user_id}",
                "score": int(row.score or 0),
                "premium": premium,
                "rank": user.rank if user else "",
            })
        end = tournament.end_date
        if end.tzinfo is None:
            end = end.replace(tzinfo=UTC)
        days_left = max(0, (end - datetime.now(UTC)).days)
        return {"name": tournament.name, "members": members, "days_left": days_left}

    async def grant_champion_rewards(self, result: dict) -> dict:
        """Призы по итогам турнира: победителю Premium-дни, топ-3 — скидка.

        Вызывается из job завершения турниров. Идемпотентность обеспечивается
        статусом finished в самом finish_expired.
        """
        from src.application.services.premium_service import PremiumService
        from src.infrastructure.config.settings import Settings

        rewards = {"winner_premium_days": 0, "discounts": []}
        settings = await self.get_settings()
        premium_days = settings[KEY_PREMIUM_DAYS]
        winner_id = result.get("winner_id")
        if winner_id and premium_days > 0:
            svc = PremiumService(self._uow, Settings(bot_token="league"))
            await svc.grant(winner_id, premium_days)
            rewards["winner_premium_days"] = premium_days
            logger.info("LEAGUE: победителю %d выдано %d дней Premium", winner_id, premium_days)
        # Скидка 30% топ-3 (флаг на 7 дней, проверяется при покупке).
        top3 = result.get("top3_ids") or ([winner_id] if winner_id else [])
        for uid in top3:
            async with self._uow:
                await self._uow.app_settings.set(
                    f"{TOP3_DISCOUNT_KEY_PREFIX}{uid}", datetime.now(UTC).isoformat()
                )
            rewards["discounts"].append(uid)
        return rewards

    async def has_discount(self, user_id: int) -> bool:
        raw = await self._uow.app_settings.get(f"{TOP3_DISCOUNT_KEY_PREFIX}{user_id}")
        if not raw:
            return False
        try:
            age = datetime.now(UTC) - datetime.fromisoformat(raw)
            if age.days < 7:
                return True
        except ValueError:
            pass
        return False
