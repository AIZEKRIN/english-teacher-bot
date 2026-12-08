from dataclasses import dataclass, field
from typing import Any

from src.application.unit_of_work import UnitOfWork

DEFAULT_TOURNAMENT_NAME = "🔥 Неделя грамматики"
DEFAULT_TOURNAMENT_DESC = "Кто больше заработает XP за неделю?"
DEFAULT_TOURNAMENT_REWARD = 200


@dataclass
class TournamentView:
    """Данные для отображения турнира."""
    name: str = ""
    description: str = ""
    days_left: int = 0
    reward_xp: int = 0
    leaders: list[Any] = field(default_factory=list)
    user_position: int | None = None
    user_score: int = 0


class TournamentService:
    def __init__(self, uow: UnitOfWork):
        self._uow = uow

    async def get_view(self, user_id: int) -> TournamentView:
        """Возвращает представление активного турнира, создавая его при необходимости."""
        from src.application.services.champions_league_service import (
            KEY_DESC,
            KEY_NAME,
            KEY_REWARD_XP,
            ChampionsLeagueService,
        )

        league_settings = await ChampionsLeagueService(self._uow).get_settings()
        async with self._uow:
            tournament = await self._uow.tournaments.get_active()
            if tournament is None:
                tournament = await self._uow.tournaments.create(
                    name=league_settings[KEY_NAME],
                    description=league_settings[KEY_DESC],
                    days=7,
                    reward_xp=league_settings[KEY_REWARD_XP],
                )

            # Автоподключение пользователя к турниру
            await self._uow.tournaments.join(tournament.id, user_id)

            from datetime import datetime
            days_left = max(0, (tournament.end_date - datetime.now()).days)

            leaders = await self._uow.tournaments.get_leaderboard(
                tournament.id, limit=5
            )
            position = await self._uow.tournaments.get_user_position(
                tournament.id, user_id
            )

            return TournamentView(
                name=tournament.name or "",
                description=tournament.description or "",
                days_left=days_left,
                reward_xp=tournament.reward_xp or 0,
                leaders=leaders,
                user_position=position[0] if position else None,
                user_score=position[1] if position else 0,
            )

    async def add_score(self, user_id: int, score: int) -> bool:
        """Начисляет очки в активный турнир (вызывается при award_xp)."""
        async with self._uow:
            return await self._uow.tournaments.add_score_to_active(user_id, score)

    async def finish_expired(self) -> list[dict]:
        """Завершает истёкшие турниры: победитель + приз. Возвращает итоги.

        Идемпотентно: статус finished ставится в той же транзакции,
        повторный вызов не выдаст приз дважды.
        """
        results = []
        async with self._uow:
            expired = await self._uow.tournaments.get_expired_active()
            for t in expired:
                leaders = await self._uow.tournaments.get_leaderboard(t.id, limit=1)
                winner_id = None
                winner_score = 0
                if leaders and (leaders[0].score or 0) > 0:
                    winner_id = int(leaders[0].user_id)
                    winner_score = int(leaders[0].score or 0)
                participants = await self._uow.tournaments.get_participant_ids(t.id)
                top3_rows = await self._uow.tournaments.get_leaderboard(t.id, limit=3)
                top3_ids = [int(r.user_id) for r in top3_rows if (r.score or 0) > 0]
                await self._uow.tournaments.mark_finished(t.id)
                results.append({
                    "tournament_id": t.id,
                    "name": t.name,
                    "winner_id": winner_id,
                    "winner_score": winner_score,
                    "reward_xp": t.reward_xp or 200,
                    "reward_badge": getattr(t, "reward_badge", None) or "tournament_winner",
                    "participants": participants,
                    "top3_ids": top3_ids,
                })
        return results
