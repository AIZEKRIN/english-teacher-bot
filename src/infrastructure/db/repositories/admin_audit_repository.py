"""Репозиторий журнала действий администраторов."""
from sqlalchemy import select

from src.infrastructure.db.models.admin_audit_orm import AdminAuditORM


class AdminAuditRepository:
    def __init__(self, session):
        self._session = session

    async def add(
        self,
        admin_id: int,
        action: str,
        target_user_id: int | None = None,
        details: str | None = None,
    ) -> AdminAuditORM:
        entry = AdminAuditORM(
            admin_id=admin_id,
            action=action,
            target_user_id=target_user_id,
            details=details,
        )
        self._session.add(entry)
        await self._session.flush()
        return entry

    async def recent(self, limit: int = 20) -> list[AdminAuditORM]:
        result = await self._session.execute(
            select(AdminAuditORM)
            .order_by(AdminAuditORM.created_at.desc(), AdminAuditORM.id.desc())
            .limit(limit)
        )
        return list(result.scalars().all())
