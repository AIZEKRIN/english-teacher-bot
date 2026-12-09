"""Тесты Волны 1: персистентный FSM, kill-switch бюджета, алерты."""

import pytest
from aiogram.fsm.storage.base import StorageKey
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import StaticPool

from src.application.services.ai_service import AIService
from src.infrastructure.config.settings import Settings
from src.infrastructure.fsm_storage import SQLiteStorage

pytestmark = pytest.mark.asyncio


@pytest.fixture
async def storage():
    eng = create_async_engine(
        "sqlite+aiosqlite:///:memory:", poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    s = SQLiteStorage(eng)
    await s.init()
    yield s
    await eng.dispose()


def _key(user_id=1):
    return StorageKey(bot_id=1, chat_id=user_id, user_id=user_id)


async def test_fsm_state_roundtrip(storage):
    await storage.set_state(_key(), "TestFSM:taking_test")
    assert await storage.get_state(_key()) == "TestFSM:taking_test"
    await storage.set_state(_key(), None)
    assert await storage.get_state(_key()) is None


async def test_fsm_data_survives_new_instance(storage):
    """Имитация рестарта: новый объект хранилища на той же базе видит данные."""
    await storage.set_data(_key(), {"current": 3, "score": 2})
    restarted = SQLiteStorage(storage._engine)
    data = await restarted.get_data(_key())
    assert data == {"current": 3, "score": 2}


async def test_fsm_isolation_between_users(storage):
    await storage.set_state(_key(1), "A")
    await storage.set_state(_key(2), "B")
    assert await storage.get_state(_key(1)) == "A"
    assert await storage.get_state(_key(2)) == "B"


async def test_budget_kill_switch(uow):
    class FakeClient:
        pass
    settings = Settings(bot_token="test", _env_file=None, ai_daily_budget_rub=0.01, ADMIN_IDS="999")
    svc = AIService(FakeClient(), uow, settings)
    # Накапливаем расход выше бюджета.
    await svc.record_success(1, input_tokens=100_000, output_tokens=50_000, model="openai/gpt-4o-mini")
    with pytest.raises(RuntimeError, match="лимит расходов"):
        await svc._check_quota(1)
    # Админа бюджет не ограничивает.
    await svc._check_quota(999)


async def test_budget_zero_means_unlimited(uow):
    class FakeClient:
        pass
    settings = Settings(bot_token="test", _env_file=None, ai_daily_budget_rub=0.0)
    svc = AIService(FakeClient(), uow, settings)
    await svc.record_success(1, input_tokens=1_000_000, output_tokens=1_000_000, model="openai/gpt-4o-mini")
    await svc._check_quota(1)  # не должно бросить


async def test_alert_throttle():
    from src.infrastructure import alerts

    sent = []

    class FakeBot:
        async def send_message(self, uid, text, parse_mode=None):
            sent.append(uid)

    alerts._last_sent.clear()
    bot = FakeBot()
    await alerts.notify_admins(bot, [1], "test_kind", "first")
    await alerts.notify_admins(bot, [1], "test_kind", "second")  # троттлинг
    assert sent == [1]
    await alerts.notify_admins(bot, [1], "other_kind", "third")  # другой тип — проходит
    assert sent == [1, 1]


async def test_alert_first_send_on_fresh_host(monkeypatch):
    """Регрессия: на свежем хосте первый алерт типа НЕ должен теряться.

    time.monotonic() отсчитывается от загрузки системы, поэтому на только что
    перезагруженном VPS/раннере его значение меньше cooldown. Старый код
    сравнивал `now - 0 < cooldown` и молча подавлял самый первый алерт.
    """
    from src.infrastructure import alerts

    sent = []

    class FakeBot:
        async def send_message(self, uid, text, parse_mode=None):
            sent.append(uid)

    alerts._last_sent.clear()
    # Эмулируем uptime = 5 секунд (свежий хост): меньше cooldown в 600с.
    monkeypatch.setattr(alerts.time, "monotonic", lambda: 5.0)
    await alerts.notify_admins(FakeBot(), [1], "fresh_kind", "hi")
    assert sent == [1]
