"""Тесты реферальной системы: process_referral + поля referred_by/referrals_count."""
import pytest

pytestmark = pytest.mark.asyncio


async def test_referral_awards_both_and_updates_fields(uow, user_service):
    await user_service.register(100, "inviter", "Inviter")
    await user_service.register(200, "newbie", "Newbie")

    ok = await user_service.process_referral(user_id=200, referrer_id=100)
    assert ok is True

    inviter = await user_service.get_user(100)
    invited = await user_service.get_user(200)
    assert inviter.xp == 100
    assert invited.xp == 100
    assert inviter.referrals_count == 1
    assert invited.referred_by == 100


async def test_self_referral_rejected(uow, user_service):
    await user_service.register(100, "u", "U")
    assert await user_service.process_referral(100, 100) is False
    user = await user_service.get_user(100)
    assert user.xp == 0
    assert user.referred_by is None


async def test_unknown_referrer_rejected(uow, user_service):
    await user_service.register(200, "newbie", "Newbie")
    assert await user_service.process_referral(200, 999) is False
    invited = await user_service.get_user(200)
    assert invited.xp == 0
    assert invited.referred_by is None


async def test_existing_user_with_xp_rejected(uow, user_service):
    await user_service.register(100, "inviter", "Inviter")
    await user_service.register(200, "old", "Old")
    await user_service.award_xp(200, 10)  # пользователь уже зарабатывал XP

    assert await user_service.process_referral(200, 100) is False
    inviter = await user_service.get_user(100)
    invited = await user_service.get_user(200)
    assert inviter.xp == 0
    assert invited.xp == 10
    assert invited.referred_by is None


async def test_double_referral_rejected(uow, user_service):
    await user_service.register(100, "inviter", "Inviter")
    await user_service.register(300, "inviter2", "Inviter2")
    await user_service.register(200, "newbie", "Newbie")

    assert await user_service.process_referral(200, 100) is True
    # Повторный переход по другой ссылке не должен начислять бонус ещё раз.
    assert await user_service.process_referral(200, 300) is False

    invited = await user_service.get_user(200)
    second_inviter = await user_service.get_user(300)
    assert invited.referred_by == 100
    assert invited.xp == 100
    assert second_inviter.xp == 0
    assert second_inviter.referrals_count == 0
