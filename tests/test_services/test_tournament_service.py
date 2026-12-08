"""Тесты TournamentService: get_view, add_score."""
import pytest

pytestmark = pytest.mark.asyncio


# ═══════════════════════════════════════════════
# get_view — создаёт турнир и присоединяет пользователя
# ═══════════════════════════════════════════════
async def test_get_view_creates_and_joins(tournament_service, user_service):
    # Регистрируем пользователя
    await user_service.register(100, "u", "U")

    view = await tournament_service.get_view(user_id=100)
    assert view.name  # непустое имя
    assert view.days_left >= 0
    assert view.reward_xp > 0
    assert view.user_position == 1  # первый участник
    assert view.user_score == 0


async def test_get_view_second_user_also_joins(
    tournament_service, user_service,
):
    await user_service.register(100, "u1", "U1")
    await user_service.register(200, "u2", "U2")

    await tournament_service.get_view(user_id=100)
    view = await tournament_service.get_view(user_id=200)

    # Оба в турнире
    assert view.user_position is not None
    # Лидерборд содержит минимум 2 участника
    # (leaders — список ORM/dict, зависит от репозитория; проверим через len)
    assert len(view.leaders) >= 2


# ═══════════════════════════════════════════════
# add_score
# ═══════════════════════════════════════════════
async def test_add_score_to_active(tournament_service, user_service):
    await user_service.register(100, "u", "U")
    # Создаём активный турнир
    await tournament_service.get_view(user_id=100)

    # Начисляем 3 очка
    await tournament_service.add_score(user_id=100, score=3)

    view = await tournament_service.get_view(user_id=100)
    assert view.user_score == 3


async def test_award_xp_also_adds_to_tournament(
    tournament_service, user_service,
):
    """Интеграция: award_xp → турнирные очки (Шаг C)."""
    await user_service.register(100, "u", "U")
    # Первое обращение создаст активный турнир
    await tournament_service.get_view(user_id=100)

    # award_xp должен сам добавить очки
    await user_service.award_xp(100, 25)

    view = await tournament_service.get_view(user_id=100)
    assert view.user_score == 25
