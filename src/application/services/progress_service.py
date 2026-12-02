from datetime import UTC, datetime, timedelta
from src.application.unit_of_work import UnitOfWork

class ProgressService:
    def __init__(self,uow:UnitOfWork): self._uow=uow
    async def snapshot(self,user_id:int)->dict:
        async with self._uow:
            user=await self._uow.users.get_by_telegram_id(user_id)
            points=await self._uow.knowledge.get_progress(user_id)
            mistakes=await self._uow.mistakes.count(user_id)
            due=sum(1 for _,s in points if not s or not s.next_review_at or s.next_review_at <= datetime.now(UTC))
            avg=round(sum((s.mastery if s else 0) for _,s in points)/len(points)) if points else 0
            return {"xp":user.xp if user else 0,"rank":user.rank if user else "Beginner","streak":user.streak if user else 0,"max_streak":user.max_streak if user else 0,"mastery":avg,"knowledge":len(points),"due":due,"mistakes":mistakes}
