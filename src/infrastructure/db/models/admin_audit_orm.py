"""Журнал действий администраторов (бан, выдача premium, XP, рассылки)."""
from datetime import datetime

from sqlalchemy import func
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.db.base import Base


class AdminAuditORM(Base):
    __tablename__ = "admin_audit"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    admin_id: Mapped[int]
    action: Mapped[str]
    target_user_id: Mapped[int | None]
    details: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    def __repr__(self) -> str:
        return f"<AdminAudit(admin={self.admin_id}, action='{self.action}', target={self.target_user_id})>"
