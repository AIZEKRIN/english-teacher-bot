from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.db.models.tournament_orm import TournamentORM
from src.infrastructure.db.models.tournament_participant_orm import (
    TournamentParticipantORM,
)
from src.infrastructure.db.models.user_orm import UserORM


class TournamentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ---------- турнир ----------

    async def get_active(self) -> TournamentORM | None:
        """Активный турнир (по окну дат и статусу)."""
        now = datetime.now(UTC)
        result = await self._session.execute(
            select(TournamentORM)
            .where(
                TournamentORM.status == "active",
                TournamentORM.start_date <= now,
                TournamentORM.end_date >= now,
            )
            .order_by(TournamentORM.id.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def create(
        self,
        name: str,
        description: str,
        days: int = 7,
        reward_xp: int = 200,
        reward_badge: str = "tournament_winner",
    ) -> TournamentORM:
        """Создаёт новый турнир."""
        tournament = TournamentORM(
            name=name,
            description=description,
            start_date=datetime.now(UTC),
            end_date=datetime.now(UTC) + timedelta(days=days),
            status="active",
            reward_xp=reward_xp,
            reward_badge=reward_badge,
        )
        self._session.add(tournament)
        await self._session.flush()
        await self._session.refresh(tournament)
        return tournament

    async def get_expired_active(self) -> list[TournamentORM]:
        """Турниры со статусом active, у которых истёк срок (для завершения)."""
        now = datetime.now(UTC)
        result = await self._session.execute(
            select(TournamentORM).where(
                TournamentORM.status == "active",
                TournamentORM.end_date < now.replace(tzinfo=None),
            )
        )
        expired = list(result.scalars().all())
        # Совместимость с aware-датами (PostgreSQL).
        result2 = await self._session.execute(
            select(TournamentORM).where(
                TournamentORM.status == "active",
                TournamentORM.end_date < now,
            )
        )
        for t in result2.scalars().all():
            if t not in expired:
                expired.append(t)
        return expired

    async def mark_finished(self, tournament_id: int) -> None:
        await self._session.execute(
            update(TournamentORM)
            .where(TournamentORM.id == tournament_id)
            .values(status="finished")
        )

    async def get_participant_ids(self, tournament_id: int) -> list[int]:
        result = await self._session.execute(
            select(TournamentParticipantORM.user_id).where(
                TournamentParticipantORM.tournament_id == tournament_id
            )
        )
        return [int(r[0]) for r in result.all()]

    # ---------- участники ----------

    async def join(self, tournament_id: int, user_id: int) -> bool:
        """Добавляет участника. True — если добавлен впервые."""
        result = await self._session.execute(
            select(TournamentParticipantORM).where(
                TournamentParticipantORM.tournament_id == tournament_id,
                TournamentParticipantORM.user_id == user_id,
            ).limit(1)
        )
        if result.scalar_one_or_none() is not None:
            return False
        try:
            async with self._session.begin_nested():
                self._session.add(
                    TournamentParticipantORM(
                        tournament_id=tournament_id,
                        user_id=user_id,
                        score=0,
                    )
                )
                await self._session.flush()
        except IntegrityError:
            return False
        return True

    async def add_score(self, tournament_id: int, user_id: int, score: int) -> None:
        """Начисляет очки участнику (upsert: добавит, если ещё не участвует)."""
        result = await self._session.execute(
            select(TournamentParticipantORM).where(
                TournamentParticipantORM.tournament_id == tournament_id,
                TournamentParticipantORM.user_id == user_id,
            )
        )
        participant = result.scalar_one_or_none()
        if participant is not None:
            participant.score = (participant.score or 0) + score
            await self._session.flush()
        else:
            try:
                async with self._session.begin_nested():
                    self._session.add(
                        TournamentParticipantORM(
                            tournament_id=tournament_id,
                            user_id=user_id,
                            score=score,
                        )
                    )
                    await self._session.flush()
            except IntegrityError:
                # Another request created the participant concurrently; apply the score now.
                result = await self._session.execute(
                    select(TournamentParticipantORM).where(
                        TournamentParticipantORM.tournament_id == tournament_id,
                        TournamentParticipantORM.user_id == user_id,
                    )
                )
                participant = result.scalar_one_or_none()
                if participant is not None:
                    participant.score = (participant.score or 0) + score
                    await self._session.flush()

    async def add_score_to_active(self, user_id: int, score: int) -> bool:
        """Начисляет очки в активный турнир. False — активного турнира нет."""
        tournament = await self.get_active()
        if tournament is None:
            return False
        await self.add_score(tournament.id, user_id, score)
        return True

    # ---------- статистика ----------

    async def get_leaderboard(self, tournament_id: int, limit: int = 10):
        """Таблица лидеров турнира (с именами пользователей)."""
        result = await self._session.execute(
            select(
                TournamentParticipantORM.user_id,
                TournamentParticipantORM.score,
                UserORM.full_name,
                UserORM.username,
            )
            .join(UserORM, UserORM.user_id == TournamentParticipantORM.user_id)
            .where(TournamentParticipantORM.tournament_id == tournament_id)
            .order_by(TournamentParticipantORM.score.desc())
            .limit(limit)
        )
        return list(result.all())

    async def get_user_position(
        self, tournament_id: int, user_id: int
    ) -> tuple[int, int] | None:
        """Позиция и очки пользователя без загрузки всего турнира в Python."""
        ranked = (
            select(
                TournamentParticipantORM.user_id,
                TournamentParticipantORM.score,
                func.row_number().over(
                    order_by=(
                        TournamentParticipantORM.score.desc(),
                        TournamentParticipantORM.user_id.asc(),
                    )
                ).label("position"),
            )
            .where(TournamentParticipantORM.tournament_id == tournament_id)
            .subquery()
        )
        result = await self._session.execute(
            select(ranked.c.position, ranked.c.score)
            .where(ranked.c.user_id == user_id)
        )
        row = result.first()
        return (int(row.position), int(row.score or 0)) if row else None
