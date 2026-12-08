from sqlalchemy import select

from src.infrastructure.db.models.learner_memory_orm import LearnerMemoryORM


class MemoryRepository:
    def __init__(self,session): self._session=session
    async def get_all(self,user_id):
        r=await self._session.execute(select(LearnerMemoryORM).where(LearnerMemoryORM.user_id==user_id).order_by(LearnerMemoryORM.updated_at.desc()).limit(30)); return list(r.scalars())
    async def set(self,user_id,key,value):
        r=await self._session.execute(select(LearnerMemoryORM).where(LearnerMemoryORM.user_id==user_id,LearnerMemoryORM.key==key)); row=r.scalar_one_or_none()
        if row is None: row=LearnerMemoryORM(user_id=user_id,key=key,value=value); self._session.add(row)
        else: row.value=value
        await self._session.flush(); return row
