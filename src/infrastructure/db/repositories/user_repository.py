from datetime import UTC, datetime

from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.db.models.user_orm import UserORM


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_or_create(
        self,
        user_id: int,
        username: str | None,
        full_name: str | None,
    ) -> UserORM:
        result = await self._session.execute(
            select(UserORM).where(UserORM.user_id == user_id)
        )
        user = result.scalar_one_or_none()

        if user is None:
            user = UserORM(
                user_id=user_id,
                username=username,
                full_name=full_name,
                streak=1,
                max_streak=1,
                last_activity=datetime.now(UTC),
            )
            try:
                async with self._session.begin_nested():
                    self._session.add(user)
                    await self._session.flush()
            except IntegrityError:
                result = await self._session.execute(
                    select(UserORM).where(UserORM.user_id == user_id)
                )
                user = result.scalar_one_or_none()
            else:
                await self._session.refresh(user)

        return user

    async def get_by_telegram_id(self, user_id: int) -> UserORM | None:
        """Получить пользователя по Telegram ID."""
        result = await self._session.execute(
            select(UserORM).where(UserORM.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def add_xp(self, user_id: int, amount: int) -> None:
        await self._session.execute(
            update(UserORM)
            .where(UserORM.user_id == user_id)
            .values(xp=UserORM.xp + amount)
        )

    async def update_activity(
        self, user_id: int, streak: int, max_streak: int
    ) -> None:
        """Обновляет стрик и время последней активности."""
        await self._session.execute(
            update(UserORM)
            .where(UserORM.user_id == user_id)
            .values(
                streak=streak,
                max_streak=max_streak,
                last_activity=datetime.now(UTC),
            )
        )

    async def add_stats(self, user_id: int, correct: int, total: int) -> None:
        """Добавляет статистику ответов (для точности)."""
        await self._session.execute(
            update(UserORM)
            .where(UserORM.user_id == user_id)
            .values(
                total_correct=UserORM.total_correct + correct,
                total_questions=UserORM.total_questions + total,
            )
        )

    async def update_rank(self, user_id: int, rank: str) -> None:
        """Устанавливает новый ранг пользователя."""
        await self._session.execute(
            update(UserORM)
            .where(UserORM.user_id == user_id)
            .values(rank=rank)
        )

    async def set_referral(self, user_id: int, referrer_id: int) -> bool:
        """Атомарно фиксирует пригласившего, только если поле ещё пустое.

        Условие referred_by IS NULL защищает от повторного начисления
        при конкурентных переходах по разным ссылкам.
        """
        result = await self._session.execute(
            update(UserORM)
            .where(
                UserORM.user_id == user_id,
                UserORM.referred_by.is_(None),
            )
            .values(referred_by=referrer_id)
        )
        return result.rowcount == 1

    async def increment_referrals(self, user_id: int) -> None:
        """+1 к счётчику приглашённых друзей."""
        await self._session.execute(
            update(UserORM)
            .where(UserORM.user_id == user_id)
            .values(referrals_count=UserORM.referrals_count + 1)
        )

    async def set_banned(self, user_id: int, banned: bool) -> bool:
        """Бан/разбан. False — пользователь не найден.

        Сначала проверяем существование: rowcount у UPDATE может быть 0,
        если значение не изменилось (повторный бан/разбан).
        """
        exists = await self._session.execute(
            select(UserORM.id).where(UserORM.user_id == user_id)
        )
        if exists.scalar_one_or_none() is None:
            return False
        await self._session.execute(
            update(UserORM)
            .where(UserORM.user_id == user_id)
            .values(is_banned=banned)
        )
        return True

    async def set_premium(self, user_id: int, until: datetime) -> bool:
        """Выставляет срок premium (продление вычисляет сервис). False — юзер не найден."""
        result = await self._session.execute(
            update(UserORM)
            .where(UserORM.user_id == user_id)
            .values(is_premium=True, premium_until=until)
        )
        return result.rowcount == 1

    async def get_premium_user_ids(self) -> list[int]:
        """Активные premium-пользователи (для адресной рассылки)."""
        now = datetime.now(UTC)
        result = await self._session.execute(
            select(UserORM.user_id).where(
                UserORM.is_banned.is_(False),
                UserORM.is_premium.is_(True),
                or_(UserORM.premium_until.is_(None), UserORM.premium_until > now),
            )
        )
        return list(result.scalars().all())

    async def get_all_user_ids(self) -> list[int]:
        """Все Telegram ID пользователей (для рассылок планировщика)."""
        result = await self._session.execute(select(UserORM.user_id))
        return list(result.scalars().all())

    async def get_active_user_ids(self) -> list[int]:
        """Все незабаненные пользователи (для админ-рассылок)."""
        result = await self._session.execute(
            select(UserORM.user_id).where(UserORM.is_banned.is_(False))
        )
        return list(result.scalars().all())

    async def get_leaderboard(self, limit: int = 10) -> list[UserORM]:
        result = await self._session.execute(
            select(UserORM)
            .order_by(UserORM.xp.desc())
            .limit(limit)
        )
        return list(result.scalars().all())
