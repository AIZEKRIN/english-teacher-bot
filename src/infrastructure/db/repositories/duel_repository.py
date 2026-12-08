"""Репозиторий для дуэлей."""
import json
import random
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, or_, select, update

from src.infrastructure.db.models.duel_orm import DuelORM
from src.infrastructure.db.models.test_orm import TestORM


class DuelRepository:
    def __init__(self, session):
        self._session = session

    async def get_random_tests(self, limit: int = 10) -> list[dict]:
        """Взять N случайных вопросов из всех тестов."""
        result = await self._session.execute(select(TestORM))
        tests = result.scalars().all()

        if len(tests) > limit:
            tests = random.sample(list(tests), limit)

        items = []
        for t in tests:
            options = t.options
            if isinstance(options, str):
                try:
                    options = json.loads(options)
                except (ValueError, TypeError):
                    options = [options]
            items.append({
                "question": t.question,
                "options": list(options),
                "correct": int(t.correct),
                "explanation": getattr(t, "explanation", None),
            })
        return items

    async def create(self, player1_id: int, questions: list[dict]) -> DuelORM:
        duel = DuelORM(
            player1_id=player1_id,
            status="waiting",
            questions=questions,
        )
        self._session.add(duel)
        await self._session.flush()
        await self._session.refresh(duel)
        return duel

    async def get_by_id(self, duel_id: int) -> DuelORM | None:
        result = await self._session.execute(
            select(DuelORM).where(DuelORM.id == duel_id)
        )
        return result.scalar_one_or_none()

    async def find_waiting(self, exclude_user_id: int) -> DuelORM | None:
        """Самая старая дуэль в ожидании (не своя, не старше 30 минут).

        Поле created_at может быть NULL в старых таблицах — такие
        дуэли тоже учитываем, чтобы они не становились «невидимыми».
        """
        cutoff = datetime.now(UTC) - timedelta(minutes=30)
        result = await self._session.execute(
            select(DuelORM)
            .where(
                DuelORM.status == "waiting",
                DuelORM.player1_id != exclude_user_id,
                or_(
                    DuelORM.created_at.is_(None),
                    DuelORM.created_at > cutoff,
                ),
            )
            .order_by(DuelORM.created_at.asc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def try_join(self, duel_id: int, user_id: int) -> bool:
        """Атомарный захват ожидающей дуэли одним UPDATE.

        Условие status='waiting' гарантирует, что при конкурентном
        присоединении двух игроков победит только один (rowcount == 1).
        """
        result = await self._session.execute(
            update(DuelORM)
            .where(
                DuelORM.id == duel_id,
                DuelORM.status == "waiting",
                DuelORM.player1_id != user_id,
            )
            .values(player2_id=user_id, status="active")
        )
        return result.rowcount == 1

    async def get_active(self) -> list[DuelORM]:
        result = await self._session.execute(select(DuelORM).where(DuelORM.status == "active"))
        return list(result.scalars().all())

    async def get_user_duels(self, user_id: int, limit: int = 10) -> list[DuelORM]:
        result = await self._session.execute(
            select(DuelORM)
            .where(
                (DuelORM.player1_id == user_id) | (DuelORM.player2_id == user_id)
            )
            .order_by(DuelORM.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def count_wins(self, user_id: int) -> int:
        """Сколько дуэлей выиграно (для достижения «Дуэлянт» и профиля)."""
        result = await self._session.execute(
            select(func.count()).select_from(DuelORM).where(
                DuelORM.winner_id == user_id
            )
        )
        return result.scalar_one()
