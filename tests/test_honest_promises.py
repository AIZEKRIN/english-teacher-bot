"""Тесты спринта «Честные обещания»: турниры, антифарм, speaking-mastery."""
from datetime import UTC, datetime, timedelta

import pytest

from src.application.services import antifarm_service
from src.application.services.tournament_service import TournamentService

pytestmark = pytest.mark.asyncio


async def test_tournament_finish_awards_winner_once(uow, user_service):
    await user_service.register(100, "champ", "Champ")
    await user_service.register(200, "other", "Other")
    svc = TournamentService(uow)
    # Создаём турнир и истёкший срок.
    view = await svc.get_view(100)
    await svc.add_score(100, 300)
    await svc.add_score(200, 100)
    async with uow:
        t = await uow.tournaments.get_active()
        t.end_date = (datetime.now(UTC) - timedelta(hours=1)).replace(tzinfo=None)

    results = await svc.finish_expired()
    assert len(results) == 1
    r = results[0]
    assert r["winner_id"] == 100
    assert r["reward_xp"] == 200
    assert set(r["participants"]) == {100, 200}
    # Повторный вызов — идемпотентен, приз не дублируется.
    assert await svc.finish_expired() == []


async def test_tournament_no_winner_zero_scores(uow, user_service):
    await user_service.register(100, "u", "U")
    svc = TournamentService(uow)
    await svc.get_view(100)
    async with uow:
        t = await uow.tournaments.get_active()
        t.end_date = (datetime.now(UTC) - timedelta(hours=1)).replace(tzinfo=None)
    results = await svc.finish_expired()
    assert results[0]["winner_id"] is None


async def test_antifarm_cooldown(uow):
    assert await antifarm_service.can_award(uow, 100, "quiz") is True
    await antifarm_service.mark_awarded(uow, 100, "quiz")
    assert await antifarm_service.can_award(uow, 100, "quiz") is False
    # Другая игра и другой юзер не затронуты.
    assert await antifarm_service.can_award(uow, 100, "songs") is True
    assert await antifarm_service.can_award(uow, 200, "quiz") is True


async def test_antifarm_expires(uow):
    await antifarm_service.mark_awarded(uow, 100, "escape")
    # Сдвигаем метку на 7 часов назад.
    async with uow:
        old = (datetime.now(UTC) - timedelta(hours=7)).isoformat()
        await uow.app_settings.set("xp_cooldown_escape_100", old)
    assert await antifarm_service.can_award(uow, 100, "escape") is True


async def test_speaking_mastery_recorded(uow, user_service):
    from src.application.services.adaptive_learning_service import AdaptiveLearningService

    await user_service.register(100, "u", "U")
    adaptive = AdaptiveLearningService(uow)
    await adaptive.sync_nodes()
    point = await adaptive.record_skill_answer(100, "speaking", True)
    assert point is not None
    points = await adaptive.get_map(100)
    speaking = [p for p in points if p.skill == "speaking"]
    assert speaking and speaking[0].attempts >= 1