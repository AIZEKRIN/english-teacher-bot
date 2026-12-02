from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.db.models.placement_profile_orm import PlacementProfileORM


class PlacementRepository:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def get(self, user_id: int) -> PlacementProfileORM | None:
        result = await self._session.execute(
            select(PlacementProfileORM).where(PlacementProfileORM.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def save(
        self,
        user_id: int,
        cefr_level: str,
        score: int,
        total: int,
        confidence: int,
        skill_scores: dict,
    ) -> PlacementProfileORM:
        profile = await self.get(user_id)
        if profile is None:
            profile = PlacementProfileORM(
                user_id=user_id,
                cefr_level=cefr_level,
                score=score,
                total=total,
                confidence=confidence,
                skill_scores=skill_scores,
                completed_at=datetime.now(UTC),
            )
            self._session.add(profile)
        else:
            profile.cefr_level = cefr_level
            profile.score = score
            profile.total = total
            profile.confidence = confidence
            profile.skill_scores = skill_scores
            profile.completed_at = datetime.now(UTC)
        await self._session.flush()
        return profile
