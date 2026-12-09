"""Тесты небольших хендлеров: Лига Чемпионов, Турниры, Прогресс, роутер-заглушка.

Сервисы подменяем лёгкими фейками (без БД) — проверяем рендер и ветки.
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from src.presentation.handlers import champions, progress, stub_handlers, tournaments

USER_ID = 100


def _message(user_id: int = USER_ID) -> MagicMock:
    msg = MagicMock()
    msg.from_user = MagicMock(id=user_id)
    msg.answer = AsyncMock()
    msg.bot = MagicMock()
    msg.bot.get_me = AsyncMock(return_value=SimpleNamespace(username="engbot"))
    return msg


# ─── Лига Чемпионов ───

def _league(name="Weekly", members=None) -> MagicMock:
    league = MagicMock()
    league.get_league = AsyncMock(return_value={"name": name, "days_left": 3, "members": members or []})
    league.get_settings = AsyncMock(return_value={
        "league_reward_xp": 200, "league_winner_premium_days": 7, "league_discount_percent": 20,
    })
    return league


async def test_show_league_formatting_prompt():
    msg = _message()
    await champions.show_league(msg, _league(name=""))
    assert "Лига формируется" in msg.answer.await_args.args[0]


async def test_show_league_renders_members():
    members = [{"user_id": USER_ID, "name": "Alice", "score": 300, "premium": True}]
    msg = _message()
    await champions.show_league(msg, _league(members=members))
    text = msg.answer.await_args.args[0]
    assert "Alice" in text and "200 XP" in text and "ref_100" in text


async def test_league_to_tournament_hint():
    cb = MagicMock()
    cb.answer = AsyncMock()
    cb.message = MagicMock()
    cb.message.answer = AsyncMock()
    await champions.league_to_tournament(cb, MagicMock())
    assert "Турниры" in cb.message.answer.await_args.args[0]


# ─── Турниры ───

def _tournament_view(leaders=None, position=None) -> MagicMock:
    svc = MagicMock()
    svc.get_view = AsyncMock(return_value=SimpleNamespace(
        name="Weekly", description="desc", days_left=2, reward_xp=200,
        leaders=leaders or [], user_position=position, user_score=42,
    ))
    return svc


async def test_show_tournament_with_leaders():
    leaders = [SimpleNamespace(full_name="Alice", username="a", user_id=100, score=300),
               SimpleNamespace(full_name=None, username="bob", user_id=200, score=100)]
    msg = _message()
    await tournaments.show_tournament(msg, _tournament_view(leaders, position=2))
    text = msg.answer.await_args.args[0]
    assert "Alice" in text and "bob" in text and "Твоё место" in text


async def test_show_tournament_no_leaders():
    msg = _message()
    await tournaments.show_tournament(msg, _tournament_view([], position=None))
    text = msg.answer.await_args.args[0]
    assert "Будь первым" in text and "не в таблице" in text


# ─── Прогресс ───

async def test_show_progress_renders_snapshot():
    svc = MagicMock()
    svc.snapshot = AsyncMock(return_value={
        "xp": 120, "rank": "B1", "streak": 3, "max_streak": 5,
        "mastery": 60, "knowledge": 12, "due": 4, "mistakes": 2,
    })
    msg = _message()
    await progress.show_progress(msg, svc)
    text = msg.answer.await_args.args[0]
    assert "120" in text and "B1" in text and "Mastery" in text


# ─── Заглушка ───

def test_stub_router_exists():
    assert stub_handlers.router.name == "stubs"
