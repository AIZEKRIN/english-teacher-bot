"""Хендлер-тесты профиля: рендер, регистрация, рейтинг, реферальная ссылка.

Чистые `_xp_tip/_render_profile` проверяем напрямую, хендлеры — с реальным
UserService на in-memory БД.
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from src.application.services.user_service import UserService
from src.presentation.handlers import profile as pf

USER_ID = 100


def _user(full_name: str = "U", rank: str = "Новичок", xp: int = 0,
          username: str = "u", user_id: int = USER_ID) -> SimpleNamespace:
    return SimpleNamespace(
        full_name=full_name, rank=rank, xp=xp, streak=0, max_streak=0,
        referrals_count=0, username=username, user_id=user_id,
    )


def _profile(user) -> dict:
    return {
        "user": user, "accuracy": 0.5, "lessons_completed": 0, "vocab_count": 0,
        "achievements_count": 0, "duels_won": 0, "placement": None,
        "mistake_count": 0, "mistakes": [], "achievements": [],
    }


def _message(user_id: int = USER_ID) -> MagicMock:
    msg = MagicMock()
    msg.from_user = MagicMock(id=user_id)
    msg.answer = AsyncMock()
    return msg


# ─── Чистые функции ───

def test_xp_tip_by_threshold():
    assert "дуэль" in pf._xp_tip(60)
    assert "тест" in pf._xp_tip(10)
    assert pf._xp_tip(1) == ""


def test_render_profile_contains_core_fields():
    text = pf._render_profile(_profile(_user(full_name="Ann", rank="A2 Explorer", xp=42)))
    assert "Профиль" in text
    assert "Ann" in text
    assert "42" in text
    assert "A2 Explorer" in text


# ─── Хендлеры ───

async def test_show_profile_unregistered_warns(uow):
    msg = _message()
    await pf.show_profile(msg, UserService(uow))
    assert "не зарегистрирован" in msg.answer.await_args.args[0]


async def test_show_profile_registered_renders(uow, user_service):
    await user_service.register(USER_ID, "u", "Name")
    msg = _message()
    await pf.show_profile(msg, user_service)
    assert any("Профиль" in c.args[0] for c in msg.answer.await_args_list)


async def test_leaderboard_empty(uow, user_service):
    msg = _message()
    await pf.show_leaderboard(msg, user_service)
    assert "Пока нет данных" in msg.answer.await_args.args[0]


async def test_leaderboard_shows_users_with_medal(uow, user_service):
    await user_service.register(USER_ID, "alice", "Alice")
    await user_service.register(200, "bob", "Bob")
    await user_service.award_xp(USER_ID, 50)
    msg = _message()
    await pf.show_leaderboard(msg, user_service)
    text = msg.answer.await_args.args[0]
    assert "Таблица лидеров" in text
    assert "Alice" in text
    assert "🥇" in text


async def test_get_ref_link_contains_ref_id(uow, user_service):
    await user_service.register(USER_ID, "u", "U")
    cb = MagicMock()
    cb.from_user = MagicMock(id=USER_ID)
    cb.answer = AsyncMock()
    cb.bot = MagicMock()
    cb.bot.get_me = AsyncMock(return_value=SimpleNamespace(username="english_bot"))
    cb.message = MagicMock()
    cb.message.answer = AsyncMock()
    await pf.get_ref_link(cb, user_service)
    assert "ref_100" in cb.message.answer.await_args.args[0]


async def test_invite_friend_menu_button_shows_ref_link(uow, user_service):
    await user_service.register(USER_ID, "u", "U")
    msg = MagicMock()
    msg.from_user = MagicMock(id=USER_ID)
    msg.bot = MagicMock()
    msg.bot.get_me = AsyncMock(return_value=SimpleNamespace(username="english_bot"))
    msg.answer = AsyncMock()
    await pf.invite_friend(msg, user_service)
    assert "ref_100" in msg.answer.await_args.args[0]
