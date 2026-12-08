"""Тесты Этапа 3 (фундамент): AdminActionsService + журнал admin_audit."""
from datetime import UTC, datetime, timedelta

import pytest

from src.application.services.admin_actions_service import AdminActionsService
from src.infrastructure.config.settings import Settings

pytestmark = pytest.mark.asyncio

ADMIN_ID = 1
USER_ID = 200


def _settings() -> Settings:
    return Settings(bot_token="test", _env_file=None, ADMIN_IDS=str(ADMIN_ID))


@pytest.fixture
def actions(uow, session_factory) -> AdminActionsService:
    return AdminActionsService(uow, _settings(), session_factory)


async def _register_user(user_service, user_id=USER_ID):
    await user_service.register(user_id, "user", "User")


# ─── Бан / разбан ───

async def test_ban_and_unban(actions, uow, user_service):
    await _register_user(user_service)
    result = await actions.ban_user(ADMIN_ID, USER_ID)
    assert result == {"banned": True, "user_id": USER_ID}
    assert (await user_service.get_user(USER_ID)).is_banned is True

    result = await actions.unban_user(ADMIN_ID, USER_ID)
    assert result["banned"] is False
    assert (await user_service.get_user(USER_ID)).is_banned is False


async def test_ban_unknown_user(actions):
    assert "error" in await actions.ban_user(ADMIN_ID, 999)


async def test_cannot_ban_admin(actions, user_service):
    await _register_user(user_service, ADMIN_ID)
    assert "error" in await actions.ban_user(ADMIN_ID, ADMIN_ID)
    assert (await user_service.get_user(ADMIN_ID)).is_banned is False


async def test_non_admin_forbidden(actions):
    with pytest.raises(PermissionError):
        await actions.ban_user(USER_ID, USER_ID)


# ─── Premium ───

async def test_grant_premium_sets_fields(actions, user_service):
    await _register_user(user_service)
    result = await actions.grant_premium(ADMIN_ID, USER_ID, days=30)
    assert "error" not in result
    user = await user_service.get_user(USER_ID)
    assert user.is_premium is True
    expected = datetime.now(UTC) + timedelta(days=30)
    assert abs((user.premium_until.replace(tzinfo=UTC) - expected).total_seconds()) < 60


async def test_grant_premium_extends_active(actions, user_service):
    await _register_user(user_service)
    first = await actions.grant_premium(ADMIN_ID, USER_ID, days=30)
    second = await actions.grant_premium(ADMIN_ID, USER_ID, days=30)
    # Продление от текущего срока: ~60 дней от сейчас, а не 30.
    delta = second["premium_until"] - first["premium_until"]
    assert timedelta(days=29) < delta < timedelta(days=31)


async def test_grant_premium_invalid_days(actions, user_service):
    await _register_user(user_service)
    assert "error" in await actions.grant_premium(ADMIN_ID, USER_ID, days=0)
    assert "error" in await actions.grant_premium(ADMIN_ID, USER_ID, days=-5)


# ─── XP ───

async def test_award_xp_updates_total(actions, user_service):
    await _register_user(user_service)
    result = await actions.award_xp(ADMIN_ID, USER_ID, 500)
    assert result["total_xp"] == 500
    assert (await user_service.get_user(USER_ID)).xp == 500


async def test_award_xp_validation(actions, user_service):
    await _register_user(user_service)
    assert "error" in await actions.award_xp(ADMIN_ID, USER_ID, 0)
    assert "error" in await actions.award_xp(ADMIN_ID, USER_ID, 999_999)
    assert "error" in await actions.award_xp(ADMIN_ID, 999, 10)


# ─── Аудитория рассылки ───

async def test_broadcast_audience_filters(actions, user_service):
    await _register_user(user_service, 200)
    await _register_user(user_service, 300)
    await _register_user(user_service, 400)
    await actions.ban_user(ADMIN_ID, 300)
    await actions.grant_premium(ADMIN_ID, 400, days=30)

    all_ids = await actions.get_broadcast_audience("all")
    premium_ids = await actions.get_broadcast_audience("premium")
    assert set(all_ids) == {200, 400}  # забаненный исключён
    assert premium_ids == [400]


# ─── Рассылка: троттлинг и учёт ───

class FakeBot:
    def __init__(self, fail_ids=()):
        self.sent = []
        self.fail_ids = set(fail_ids)

    async def send_message(self, uid, text, parse_mode=None, **kw):
        if uid in self.fail_ids:
            raise RuntimeError("blocked by user")
        self.sent.append(uid)


async def test_broadcast_sends_with_throttle(actions, user_service, monkeypatch):
    delays = []

    async def fake_sleep(seconds):
        delays.append(seconds)

    monkeypatch.setattr("src.application.services.admin_actions_service.asyncio.sleep", fake_sleep)

    await _register_user(user_service, 200)
    await _register_user(user_service, 300)
    await _register_user(user_service, 400)
    bot = FakeBot(fail_ids={300})

    result = await actions.broadcast(bot, ADMIN_ID, "Привет!", audience="all")
    assert result["sent"] == 2 and result["failed"] == 1 and result["total"] == 3
    assert bot.sent == [200, 400]
    # Обязательный троттлинг после каждой отправки.
    assert delays.count(0.05) == 3


async def test_broadcast_unknown_audience(actions):
    assert "error" in await actions.broadcast(FakeBot(), ADMIN_ID, "x", audience="vip")


# ─── Журнал аудита ───

async def test_actions_written_to_audit(actions, uow, user_service):
    await _register_user(user_service)
    await actions.ban_user(ADMIN_ID, USER_ID)
    await actions.unban_user(ADMIN_ID, USER_ID)
    await actions.grant_premium(ADMIN_ID, USER_ID, days=7)
    await actions.award_xp(ADMIN_ID, USER_ID, 10)
    await actions.broadcast(FakeBot(), ADMIN_ID, "текст", audience="all")

    entries = await uow.admin_audit.recent(limit=10)
    actions_logged = [e.action for e in entries]
    assert set(actions_logged) == {"ban", "unban", "grant_premium", "award_xp", "broadcast"}
    assert all(e.admin_id == ADMIN_ID for e in entries)
