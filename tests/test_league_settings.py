"""Тесты runtime-настроек Лиги из админки."""
import pytest

from src.application.services.champions_league_service import (
    KEY_DISCOUNT,
    KEY_NAME,
    KEY_PREMIUM_DAYS,
    KEY_REWARD_XP,
    ChampionsLeagueService,
)
from src.application.services.tournament_service import TournamentService

pytestmark = pytest.mark.asyncio


async def test_defaults_without_db(uow):
    cfg = await ChampionsLeagueService(uow).get_settings()
    assert cfg[KEY_REWARD_XP] == 200
    assert cfg[KEY_PREMIUM_DAYS] == 7
    assert cfg[KEY_DISCOUNT] == 30


async def test_set_and_get_roundtrip(uow):
    league = ChampionsLeagueService(uow)
    await league.set_setting(KEY_REWARD_XP, 500)
    await league.set_setting(KEY_PREMIUM_DAYS, 14)
    await league.set_setting(KEY_DISCOUNT, 50)
    cfg = await league.get_settings()
    assert cfg[KEY_REWARD_XP] == 500
    assert cfg[KEY_PREMIUM_DAYS] == 14
    assert cfg[KEY_DISCOUNT] == 50


async def test_validation_rejects_bad_values(uow):
    league = ChampionsLeagueService(uow)
    with pytest.raises(ValueError):
        await league.set_setting(KEY_REWARD_XP, 99999)
    with pytest.raises(ValueError):
        await league.set_setting(KEY_DISCOUNT, 95)
    with pytest.raises(ValueError):
        await league.set_setting(KEY_PREMIUM_DAYS, 100)
    with pytest.raises(ValueError):
        await league.set_setting(KEY_NAME, "")


async def test_name_change_updates_active_tournament(uow, user_service):
    await user_service.register(100, "u", "U")
    tsvc = TournamentService(uow)
    await tsvc.get_view(100)  # создаёт турнир с дефолтным именем
    league = ChampionsLeagueService(uow)
    await league.set_setting(KEY_NAME, "🎄 Новогодний марафон")
    async with uow:
        t = await uow.tournaments.get_active()
        assert t.name == "🎄 Новогодний марафон"


async def test_new_tournament_uses_custom_settings(uow, user_service):
    await user_service.register(100, "u", "U")
    league = ChampionsLeagueService(uow)
    await league.set_setting(KEY_NAME, "Кастом")
    await league.set_setting(KEY_REWARD_XP, 777)
    await TournamentService(uow).get_view(100)
    async with uow:
        t = await uow.tournaments.get_active()
        assert t.name == "Кастом"
        assert t.reward_xp == 777


async def test_rewards_use_custom_premium_days(uow, user_service):
    from datetime import UTC, datetime, timedelta

    await user_service.register(100, "champ", "Champ")
    tsvc = TournamentService(uow)
    await tsvc.get_view(100)
    await tsvc.add_score(100, 100)
    league = ChampionsLeagueService(uow)
    await league.set_setting(KEY_PREMIUM_DAYS, 14)
    async with uow:
        t = await uow.tournaments.get_active()
        t.end_date = (datetime.now(UTC) - timedelta(hours=1)).replace(tzinfo=None)
    results = await tsvc.finish_expired()
    rewards = await league.grant_champion_rewards(results[0])
    assert rewards["winner_premium_days"] == 14
