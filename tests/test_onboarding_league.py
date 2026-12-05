"""Тесты онбординга и Лиги Чемпионов."""
from datetime import UTC, datetime, timedelta

import pytest

from src.application.services import onboarding_service as ob
from src.application.services.champions_league_service import ChampionsLeagueService
from src.application.services.tournament_service import TournamentService
from src.presentation.keyboards import main_menu

pytestmark = pytest.mark.asyncio


async def test_stage_progression_monotonic(uow):
    assert await ob.get_stage(uow, 100) == ob.STAGE_NEW
    await ob.set_stage(uow, 100, ob.STAGE_DEMO)
    assert await ob.get_stage(uow, 100) == ob.STAGE_DEMO
    # Откат запрещён.
    await ob.set_stage(uow, 100, ob.STAGE_NEW)
    assert await ob.get_stage(uow, 100) == ob.STAGE_DEMO
    await ob.set_stage(uow, 100, ob.STAGE_GRADUATE)
    assert await ob.get_stage(uow, 100) == ob.STAGE_GRADUATE


def test_progressive_menu_sizes():
    new_kb = main_menu(ob.STAGE_NEW)
    grad_kb = main_menu(ob.STAGE_GRADUATE)
    new_buttons = sum(len(row) for row in new_kb.keyboard)
    grad_buttons = sum(len(row) for row in grad_kb.keyboard)
    assert new_buttons < grad_buttons
    assert new_buttons <= 8


async def test_league_rewards_winner_premium_and_discounts(uow, user_service):
    await user_service.register(100, "champ", "Champ")
    await user_service.register(200, "second", "Second")
    svc = TournamentService(uow)
    await svc.get_view(100)
    await svc.add_score(100, 500)
    await svc.add_score(200, 300)
    async with uow:
        t = await uow.tournaments.get_active()
        t.end_date = (datetime.now(UTC) - timedelta(hours=1)).replace(tzinfo=None)
    results = await svc.finish_expired()
    league = ChampionsLeagueService(uow)
    rewards = await league.grant_champion_rewards(results[0])
    assert rewards["winner_premium_days"] == 7
    champ = await user_service.get_user(100)
    assert champ.is_premium is True
    assert await league.has_discount(100) is True
    assert await league.has_discount(200) is True
    assert await league.has_discount(999) is False


async def test_league_view_marks_premium(uow, user_service):
    await user_service.register(100, "champ", "Champ")
    svc = TournamentService(uow)
    await svc.get_view(100)
    await svc.add_score(100, 100)
    league = ChampionsLeagueService(uow)
    data = await league.get_league()
    assert data["members"][0]["user_id"] == 100
    assert data["members"][0]["premium"] is False