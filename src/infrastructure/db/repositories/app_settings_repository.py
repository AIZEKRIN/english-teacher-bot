"""Репозиторий runtime-настроек (key/value)."""
from sqlalchemy import select

from src.infrastructure.db.models.app_setting_orm import AppSettingORM


class AppSettingsRepository:
    def __init__(self, session):
        self._session = session

    async def get(self, key: str, default: str | None = None) -> str | None:
        result = await self._session.execute(
            select(AppSettingORM.value).where(AppSettingORM.key == key)
        )
        value = result.scalar_one_or_none()
        return value if value is not None else default

    async def set(self, key: str, value: str) -> None:
        result = await self._session.execute(
            select(AppSettingORM).where(AppSettingORM.key == key)
        )
        row = result.scalar_one_or_none()
        if row is None:
            self._session.add(AppSettingORM(key=key, value=value))
        else:
            row.value = value
        await self._session.flush()

    async def delete(self, key: str) -> None:
        result = await self._session.execute(
            select(AppSettingORM).where(AppSettingORM.key == key)
        )
        row = result.scalar_one_or_none()
        if row is not None:
            await self._session.delete(row)
            await self._session.flush()
