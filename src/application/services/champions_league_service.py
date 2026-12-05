"""👑 Лига Чемпионов: элита недели, призы Premium-днями, вызов друга."""
from __future__ import annotations

import logging
from datetime import UTC, datetime

from src.application.unit_of_work import UnitOfWork

logger = logging.getLogger(__name__)

LEAGUE_SIZE = 10
WINNER_PREMIUM_DAYS = 7
TOP3_DISCOUNT_KEY_PREFIX = "champion_discount_"


class ChampionsLeagueService:
    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    async def get_league(self) -> dict:
        """Топ недели из активного турнира + признак Premium у каждого."""
        tournament = await self._uow.tournaments.get_active()
        if tournament is None:
            return {"name": None, "members": [], "days_left": 0}
        leaders = await self._uow.tournaments.get_leaderboard(tournament.id, limit=LEAGUE_SIZE)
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
        winner_id = result.get("winner_id")
        if winner_id:
            svc = PremiumService(self._uow, Settings(bot_token="league"))
            await svc.grant(winner_id, WINNER_PREMIUM_DAYS)
            rewards["winner_premium_days"] = WINNER_PREMIUM_DAYS
            logger.info("LEAGUE: победителю %d выдано %d дней Premium", winner_id, WINNER_PREMIUM_DAYS)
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